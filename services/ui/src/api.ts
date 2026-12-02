/** Typed client for the gateway (M1): auth and profile. The base URL comes from /config.js. */
import { appConfig } from "./config";

export type Compute = "laptop" | "free_gpu" | "paid";
export type Goal = "startup" | "portfolio" | "course_project";

/** Same fields and limits as the gateway's ProfileIn (StudentProfile without user_id). */
export interface ProfileIn {
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: Compute;
  goal: Goal;
  interests: string[];
}

export interface ProfileOut extends ProfileIn {
  user_id: string;
  version: number;
  updated_at: string;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type FetchFn = typeof fetch;

/** FastAPI errors: {"detail": "text"} or {"detail": [{"loc": [...], "msg": "..."}]}. */
export function messageOf(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${String((d.loc ?? []).slice(-1)[0])}: ${d.msg}`)
      .join("; ");
  }
  return `request failed (${status})`;
}

export class Api {
  private token: string | null;
  private readonly fetchFn: FetchFn;

  constructor(token: string | null = null, fetchFn: FetchFn = (...args) => fetch(...args)) {
    this.token = token;
    this.fetchFn = fetchFn;
  }

  async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    const response = await this.fetchFn(`${appConfig().apiBaseUrl}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data: unknown = await response.json().catch(() => null);
    if (!response.ok) throw new ApiError(response.status, messageOf(data, response.status));
    return data as T;
  }

  async register(email: string, password: string): Promise<void> {
    await this.request("POST", "/auth/register", { email, password });
  }

  async login(email: string, password: string): Promise<string> {
    const data = await this.request<{ access_token: string }>("POST", "/auth/login", {
      email,
      password,
    });
    this.token = data.access_token;
    return data.access_token;
  }

  /** The saved profile, or null if the student has none yet. */
  async getProfile(): Promise<ProfileOut | null> {
    try {
      return await this.request<ProfileOut>("GET", "/profile");
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  }

  async saveProfile(profile: ProfileIn): Promise<ProfileOut> {
    return this.request<ProfileOut>("PUT", "/profile", profile);
  }
}

// ---- Runs (S31): discover, status, answer, approve -------------------------------------

export type RunState =
  | "queued"
  | "running"
  | "waiting_answer"
  | "waiting_approval"
  | "done"
  | "error"
  | "stopped_budget"
  | "blocked";

export const FINISHED: ReadonlySet<RunState> = new Set(["done", "error", "stopped_budget", "blocked"]);

export type VerdictLabel = "GO" | "PIVOT" | "NO-GO" | "INSUFFICIENT_EVIDENCE";

export interface PendingApproval {
  action: string;
  estimated_cost_usd: number;
}

export interface RunStatus {
  run_id: string;
  kind: string;
  state: RunState;
  spend_usd: number;
  question: string | null;
  approval: PendingApproval | null;
  result: Record<string, unknown> | null;
  error: string | null;
}

/** One line of the discover result (orchestrator's rank()). */
export interface RankedIdea {
  rank: number;
  idea_id: string;
  title: string;
  text: string;
  verdict: VerdictLabel;
  score: number | null; // 0-100 (the verdict score), null if a gate failed
  stability: string;
  reason: string;
}

export interface DiscoverResult {
  ideas: RankedIdea[];
  rounds: number;
  message?: string;
}

export interface Started {
  run_id: string;
  state: RunState;
}

export interface RunsApi {
  token: string | null;
  discover(niche: string | null, count: number): Promise<Started>;
  getRun(runId: string): Promise<RunStatus>;
  approve(runId: string, approve: boolean): Promise<void>;
  answer(runId: string, text: string): Promise<void>;
}

export class GatewayRuns implements RunsApi {
  readonly token: string | null;
  private readonly api: Api;

  constructor(token: string | null, fetchFn?: FetchFn) {
    this.token = token;
    this.api = new Api(token, fetchFn);
  }

  discover(niche: string | null, count: number): Promise<Started> {
    return this.api.request<Started>("POST", "/discover", { niche: niche || null, count });
  }

  getRun(runId: string): Promise<RunStatus> {
    return this.api.request<RunStatus>("GET", `/runs/${encodeURIComponent(runId)}`);
  }

  async approve(runId: string, approve: boolean): Promise<void> {
    await this.api.request("POST", `/runs/${encodeURIComponent(runId)}/approve`, { approve });
  }

  async answer(runId: string, text: string): Promise<void> {
    await this.api.request("POST", `/runs/${encodeURIComponent(runId)}/answer`, { text });
  }
}
