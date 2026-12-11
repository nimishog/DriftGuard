import type { DriftMetrics, HealthStatus, ModelsResponse, PipelineEvent } from "../lib/api";

export const status = (over: Partial<HealthStatus> = {}): HealthStatus => ({
  status: "ok",
  model_version: "v1",
  pipeline_state: "Healthy",
  validation_score: 0.912,
  live_metrics: { accuracy: 0.9, f1: 0.88, n: 400 },
  latency_ms: { p50: 1.4, p95: 3.2, p99: 5.1, count: 1200 },
  lock: { held: false, holder: null, ttl: null },
  cooldown_remaining: 0,
  redis: "up",
  ...over,
});

const FEATURES = ["amount", "tenure", "velocity", "balance", "channel", "hour"];

export const drift = (feature = "amount"): DriftMetrics => {
  const psi = feature === "channel" || feature === "hour";
  return {
    feature,
    features: FEATURES,
    method: psi ? "psi" : "ks",
    threshold: psi ? 0.25 : 0.05,
    latest: null,
    histogram: {
      bins: psi ? ["web", "mobile", "pos", "atm"] : ["40", "60", "80", "100", "120", "140"],
      ref: psi ? [0.4, 0.35, 0.2, 0.05] : [0.05, 0.2, 0.3, 0.3, 0.1, 0.05],
      live: psi ? [0.2, 0.2, 0.2, 0.4] : [0.0, 0.05, 0.1, 0.2, 0.35, 0.3],
    },
    trend: [
      { ts: 1, value: psi ? 0.02 : 0.61, breached: false, window_id: `${feature}-w1` },
      { ts: 2, value: psi ? 0.05 : 0.42, breached: false, window_id: `${feature}-w2` },
      { ts: 3, value: psi ? 0.41 : 0.0001, breached: true, window_id: `${feature}-w3` },
    ],
  };
};

export const models = (active = "v2"): ModelsResponse => {
  const rows = [
    { version: "v1", trigger_cause: "bootstrap", champion_score: null, challenger_score: 0.91, created_at: 1 },
    { version: "v2", trigger_cause: "drift:amount,velocity", champion_score: 0.64, challenger_score: 0.9, created_at: 2 },
    { version: "v3", trigger_cause: "drift:channel", champion_score: 0.9, challenger_score: 0.86, created_at: 3 },
  ].map((r) => ({
    ...r,
    status: (r.version === "v3" ? "Rejected" : r.version === active ? "Active" : "Archived") as
      | "Active"
      | "Archived"
      | "Rejected",
    is_active: r.version === active,
  }));
  return { active_version: active, models: rows, latest_run: rows[2] };
};

export const event = (over: Partial<PipelineEvent> = {}): PipelineEvent => ({
  id: `${Math.random()}`,
  ts: 1765450000,
  tag: "DRIFT",
  type: "drift_detected",
  message: "KS breach on amount (p=0.0001)",
  payload: {},
  ...over,
});
