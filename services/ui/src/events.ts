/** Live run progress (U3) from GET /runs/{id}/events (Server-Sent Events).
 *
 * EventSource cannot send an Authorization header, so a fetch-based client is used and the
 * token never goes into the URL. Each event's id is its seq: the client resends it as
 * Last-Event-ID when it reconnects, so the stream resumes without gaps or repeats.
 */
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { reportUnauthorized } from "./api";
import { appConfig } from "./config";

/** The server refused the stream (401/403): retrying cannot help. */
export class StreamRefused extends Error {}

export type RunEventType =
  | "agent_started"
  | "tool_call"
  | "llm_call"
  | "question"
  | "approval_needed"
  | "spend"
  | "result"
  | "error"
  | "done";

export interface RunEvent {
  run_id: string;
  seq: number;
  type: RunEventType;
  agent: string | null;
  message: string;
  data: Record<string, unknown>;
  spend_usd_total: number;
  ts: string;
}

export interface Progress {
  lastSeq: number;
  agent: string | null; // the agent running now
  agents: string[]; // every agent started, in order
  toolCalls: { agent: string | null; message: string }[];
  spendUsd: number;
  finished: boolean;
  error: string | null;
}

export const START: Progress = {
  lastSeq: -1,
  agent: null,
  agents: [],
  toolCalls: [],
  spendUsd: 0,
  finished: false,
  error: null,
};

const MAX_TOOL_CALLS = 50; // keep the panel (and memory) small on long runs

/** Fold one event into the panel state; repeated or older events change nothing. */
export function applyEvent(state: Progress, event: RunEvent): Progress {
  if (event.seq <= state.lastSeq) return state;
  const next: Progress = {
    ...state,
    lastSeq: event.seq,
    spendUsd: Math.max(state.spendUsd, event.spend_usd_total),
  };
  switch (event.type) {
    case "agent_started":
      next.agent = event.agent;
      if (event.agent && !state.agents.includes(event.agent)) {
        next.agents = [...state.agents, event.agent];
      }
      break;
    case "tool_call":
      next.toolCalls = [...state.toolCalls, { agent: event.agent, message: event.message }].slice(
        -MAX_TOOL_CALLS,
      );
      break;
    case "error":
      next.error = event.message || "the run failed";
      break;
    case "done":
      next.finished = true;
      next.agent = null;
      break;
  }
  return next;
}

/** Stream a run's events until it is done or `signal` aborts. */
export function streamRunEvents(
  runId: string,
  token: string | null,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  return fetchEventSource(`${appConfig().apiBaseUrl}/runs/${encodeURIComponent(runId)}/events`, {
    headers,
    signal,
    openWhenHidden: true, // keep the live panel current in a background tab
    async onopen(response) {
      if (response.status === 401 || response.status === 403) {
        if (response.status === 401) reportUnauthorized();
        throw new StreamRefused(`stream refused (${response.status})`);
      }
      const type = response.headers.get("content-type") ?? "";
      if (!response.ok || !type.startsWith("text/event-stream")) {
        throw new Error(`stream not available (${response.status})`); // retried
      }
    },
    onmessage(message) {
      if (!message.data) return; // keep-alive comments
      onEvent(JSON.parse(message.data) as RunEvent);
    },
    onerror(error) {
      // stop retrying once the page is done with it, or the server refused us
      if (signal.aborted || error instanceof StreamRefused) throw error;
      // otherwise return: the library retries and resumes from Last-Event-ID
    },
  });
}
