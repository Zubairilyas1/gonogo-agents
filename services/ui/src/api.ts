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

/** 401 = the token expired or is invalid: the app logs out once, wherever it happened. */
let onUnauthorized: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

export function reportUnauthorized(): void {
  onUnauthorized?.();
}

export function isAuthError(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 401 || error.status === 403);
}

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
    if (response.status === 401 && this.token) reportUnauthorized();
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

// ---- Verdict (S32): mirrors gonogo_contracts.verdict / scoring ---------------------------

export const DIMENSIONS = [
  "demand_pain",
  "competition",
  "differentiation",
  "feasibility",
  "risk",
  "learning",
] as const;
export type Dimension = (typeof DIMENSIONS)[number];

export type GateStatus = "pass" | "fail" | "not_run";
export const GATES = ["evidence", "feasibility", "risk", "duplicate"] as const;

export interface DimensionScore {
  dimension: Dimension;
  score: number | null; // 0-5, null when abstained
  confidence: number;
  evidence_ids: string[];
  reason: string;
  rubric_version: string;
  model: string;
  abstained: boolean;
}

export interface WhatIfChange {
  change: string;
  dimension: Dimension | null;
  delta: number | null;
  new_score: number;
  new_verdict: VerdictLabel;
}

export interface Verdict {
  idea_id: string;
  version: number;
  run_id: string;
  verdict: VerdictLabel;
  stability: "STABLE" | "BORDERLINE";
  score: number | null; // 0-100, null if a gate failed
  confidence: number; // 0-1
  gates: Record<(typeof GATES)[number], GateStatus>;
  reasons: string[];
  missing: string[];
  weights: Record<Dimension, number>; // add up to 100
  thresholds: { T_go: number; T_no: number; floor: number };
  scores: DimensionScore[];
  weakest_dimension: Dimension | null;
  what_would_make_go: WhatIfChange[];
  sensitivity: { runs: number; flipped: number; flips: string[] };
  versions: { engine: string; rubrics: string; profile_weights: string };
}

/** A citable piece of a knowledge-base card (EvidenceItem). */
export interface Evidence {
  evidence_id: string;
  card_id: string;
  quote: string;
  source: string;
  url: string;
}

export interface ValidateStarted extends Started {
  idea_id: string;
}

export interface IdeasApi extends RunsApi {
  validate(title: string, text: string): Promise<ValidateStarted>;
  evidence(evidenceId: string): Promise<Evidence | null>;
}

export class GatewayIdeas extends GatewayRuns implements IdeasApi {
  private readonly ideas: Api;

  constructor(token: string | null, fetchFn?: FetchFn) {
    super(token, fetchFn);
    this.ideas = new Api(token, fetchFn);
  }

  validate(title: string, text: string): Promise<ValidateStarted> {
    return this.ideas.request<ValidateStarted>("POST", "/validate", { title, text });
  }

  /** Source of one evidence id (card_id#cN), or null if it cannot be looked up. */
  async evidence(evidenceId: string): Promise<Evidence | null> {
    try {
      return await this.ideas.request<Evidence>(
        "GET",
        `/evidence/${encodeURIComponent(evidenceId)}`, // '#' must be encoded: %23
      );
    } catch {
      return null;
    }
  }
}

// ---- History, compare, challenge, what-if (S33) ------------------------------------------

export interface VerdictSummary {
  verdict: VerdictLabel;
  stability: string;
  score: number | null;
  confidence: number;
  profile_version: number;
  rubrics_version: string;
  created_at: string;
}

export interface IdeaSummary {
  id: string;
  title: string;
  source: string;
  created_at: string;
  latest_version: number | null;
  verdict: VerdictSummary | null;
}

export interface IdeasPage {
  items: IdeaSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface VersionOut {
  version: number;
  text: string;
  profile_version: number;
  created_at: string;
  verdict: VerdictSummary | null;
}

export interface CompareSide {
  idea_id: string;
  title: string;
  version: number;
  verdict: string;
  stability: string;
  score: number | null;
}

export interface DimensionDiff {
  dimension: Dimension;
  a: number | null;
  b: number | null;
  delta: number | null; // b - a; null if either side abstained
}

export interface CompareOut {
  a: CompareSide;
  b: CompareSide;
  dimensions: DimensionDiff[];
}

export interface Side {
  ideaId: string;
  version: number;
}

export interface ChallengeIn {
  version?: number;
  dimension: Dimension;
  claim: string;
  evidence_ids: string[];
}

/** Exactly one of option (index into what_would_make_go) or change. */
export type WhatIfIn = { from_version?: number } & ({ option: number } | { change: string });

export interface HistoryApi extends IdeasApi {
  listIdeas(limit?: number, offset?: number): Promise<IdeasPage>;
  versions(ideaId: string): Promise<VersionOut[]>;
  compare(a: Side, b: Side): Promise<CompareOut>;
  challenge(ideaId: string, body: ChallengeIn): Promise<Started>;
  whatIf(ideaId: string, body: WhatIfIn): Promise<Started>;
}

export class GatewayHistory extends GatewayIdeas implements HistoryApi {
  private readonly http: Api;

  constructor(token: string | null, fetchFn?: FetchFn) {
    super(token, fetchFn);
    this.http = new Api(token, fetchFn);
  }

  listIdeas(limit = 50, offset = 0): Promise<IdeasPage> {
    return this.http.request<IdeasPage>("GET", `/ideas?limit=${limit}&offset=${offset}`);
  }

  versions(ideaId: string): Promise<VersionOut[]> {
    return this.http.request<VersionOut[]>("GET", `/ideas/${encodeURIComponent(ideaId)}/versions`);
  }

  compare(a: Side, b: Side): Promise<CompareOut> {
    const q = new URLSearchParams({
      a: a.ideaId,
      b: b.ideaId,
      a_version: String(a.version),
      b_version: String(b.version),
    });
    return this.http.request<CompareOut>("GET", `/compare?${q}`);
  }

  challenge(ideaId: string, body: ChallengeIn): Promise<Started> {
    return this.http.request<Started>("POST", `/ideas/${encodeURIComponent(ideaId)}/challenge`, body);
  }

  whatIf(ideaId: string, body: WhatIfIn): Promise<Started> {
    return this.http.request<Started>("POST", `/ideas/${encodeURIComponent(ideaId)}/whatif`, body);
  }
}
