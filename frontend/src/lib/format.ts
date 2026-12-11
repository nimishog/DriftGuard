import type { EventTag, PipelineState } from "./api";

export const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(digits);

export const fmtP = (p: number | null | undefined) => {
  if (p === null || p === undefined) return "—";
  if (p === 0) return "0";
  return p < 0.001 ? p.toExponential(1) : p.toFixed(3);
};

export const clock = (ts: number) =>
  new Date(ts * 1000).toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });

export type Tone = "healthy" | "drift" | "retrain" | "swap";
export const stateTone: Record<PipelineState, Tone> = {
  Healthy: "healthy",
  "Drift Detected": "drift",
  Retraining: "retrain",
  "Hot-Swapping": "swap",
};

export const toneClasses: Record<Tone, string> = {
  healthy: "text-healthy border-healthy/40 bg-healthy/10",
  drift: "text-drift border-drift/40 bg-drift/10",
  retrain: "text-retrain border-retrain/40 bg-retrain/10",
  swap: "text-swap border-swap/40 bg-swap/10",
};
export const toneDot: Record<Tone, string> = {
  healthy: "bg-healthy",
  drift: "bg-drift",
  retrain: "bg-retrain",
  swap: "bg-swap",
};

export const tagClasses: Record<EventTag, string> = {
  STREAM: "text-accent",
  DRIFT: "text-drift",
  DOCKER: "text-retrain",
  GATE: "text-healthy",
  SERVE: "text-swap",
};
