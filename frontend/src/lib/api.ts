// Typed client for the Serving API (contract: docs/CONTRACTS.md)

export const API_URL: string =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "http://localhost:8000";

export type PipelineState = "Healthy" | "Drift Detected" | "Retraining" | "Hot-Swapping";
export type EventTag = "STREAM" | "DRIFT" | "DOCKER" | "GATE" | "SERVE";
export type SimMode = "normal" | "moderate" | "severe";
export type ModelStatus = "Active" | "Archived" | "Rejected";

export interface HealthStatus {
  status: string;
  model_version: string | null;
  pipeline_state: PipelineState;
  validation_score: number | null;
  live_metrics: { accuracy: number | null; f1: number | null; n: number };
  latency_ms: { p50: number; p95: number; p99: number; count: number };
  lock: { held: boolean; holder: string | null; ttl: number | null };
  cooldown_remaining: number;
  redis: "up" | "down";
}

export interface PipelineEvent {
  id?: string;
  ts: number;
  tag: EventTag;
  type: string;
  message: string;
  payload: Record<string, unknown>;
}

export interface Histogram {
  bins: string[];
  ref: number[];
  live: number[];
}

export interface FeatureDrift {
  feature: string;
  method: "ks" | "psi";
  statistic: number;
  p_value: number | null;
  psi: number | null;
  threshold: number;
  severity: "ok" | "warning" | "alert";
  breached: boolean;
  histogram: Histogram;
}

export interface TrendPoint {
  ts: number;
  value: number;
  breached: boolean;
  window_id: string;
}

export interface DriftMetrics {
  feature: string;
  features: string[];
  method: "ks" | "psi";
  threshold: number;
  latest: FeatureDrift | null;
  histogram: Histogram | null;
  trend: TrendPoint[];
}

export interface ModelRow {
  version: string;
  trigger_cause: string;
  champion_score: number | null;
  challenger_score: number | null;
  status: ModelStatus;
  created_at: number;
  is_active: boolean;
  metrics?: Record<string, unknown>;
}

export interface ModelsResponse {
  active_version: string | null;
  models: ModelRow[];
  latest_run: ModelRow | null;
}

export interface PredictRequest {
  amount: number;
  tenure: number;
  velocity: number;
  balance: number;
  channel: "web" | "mobile" | "pos" | "atm";
  hour: number;
}

export interface PredictResponse {
  prediction: number;
  probability: number;
  model_version: string;
  request_id: string;
  latency_ms: number;
}

export interface SimulateRequest {
  mode: SimMode;
  n: number;
  mean_shift?: number;
  var_scale?: number;
}

export interface SimulateResponse extends SimulateRequest {
  job_id: string;
  regime: "f1" | "f2";
}

export interface SwapResponse {
  version: string;
  previous_version: string | null;
  duration_ms: number;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Admin key for protected control endpoints, kept in this browser only. */
export const ADMIN_KEY_STORAGE = "driftguard-admin-key";
export const adminKey = {
  get(): string {
    try {
      return localStorage.getItem(ADMIN_KEY_STORAGE) ?? "";
    } catch {
      return "";
    }
  },
  set(value: string) {
    try {
      if (value) localStorage.setItem(ADMIN_KEY_STORAGE, value);
      else localStorage.removeItem(ADMIN_KEY_STORAGE);
    } catch {
      /* storage unavailable */
    }
  },
};

export const STATUS_POLL_MS = Number(import.meta.env.VITE_STATUS_POLL_MS ?? 2000) || 2000;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const key = adminKey.get();
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(key ? { "X-DriftGuard-Key": key } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 401) {
    throw new ApiError(401, "Admin key required — set it with the key icon in the header.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, String(detail));
  }
  return (await res.json()) as T;
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  status: () => request<HealthStatus>("/health/status"),
  drift: (feature?: string) =>
    request<DriftMetrics>(`/metrics/drift${feature ? `?feature=${encodeURIComponent(feature)}` : ""}`),
  models: () => request<ModelsResponse>("/models"),
  simulate: (body: SimulateRequest) => post<SimulateResponse>("/simulate/batch", body),
  predict: (body: PredictRequest) => post<PredictResponse>("/predict", body),
  rollback: (version: string) => post<SwapResponse>("/internal/rollback", { version }),
  eventsUrl: () => `${API_URL}/events/stream`,
};
