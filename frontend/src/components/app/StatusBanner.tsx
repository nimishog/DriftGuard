import { Field } from "../Field";
import { AnimatePresence, motion } from "framer-motion";
import { Gauge, Lock, LockOpen, ShieldCheck, Timer } from "lucide-react";
import type { ReactNode } from "react";
import type { HealthStatus } from "../../lib/api";
import { fmt, stateTone, toneClasses, toneDot } from "../../lib/format";
import { Tip } from "../ui/Tooltip";

export const TIPS = {
  champion:
    "The model version currently answering /predict. It changes when a retrained challenger is promoted or when you roll back.",
  state:
    "Where the self-healing loop is right now: Healthy → Drift Detected → Retraining → Hot-Swapping → Healthy.",
  redis:
    "Connection to Redis, which carries the feature stream, events, locks and the live model pointer. If it is down, predictions keep working but telemetry pauses.",
  validation:
    "F1 score of the active model on its holdout set when it was promoted (for v1, the bootstrap holdout).",
  liveF1:
    "F1 score on recent live predictions that have received their ground-truth label via /feedback (last 500 labelled requests).",
  liveAcc:
    "Share of recent labelled live predictions that were correct (last 500). Drops sharply when concept drift hits.",
  p50: "Median server-side inference time per /predict over the last 5,000 requests.",
  p95: "95th-percentile inference time: the slow tail. 95% of predictions are faster than this.",
  lock: "Unlocked: a retrain may start. Locked: a trainer container is running (only one at a time; the lock auto-expires after 10 min if it crashes). Cooldown: pause after the last run to prevent back-to-back retrains.",
  served: "Predictions served by this API instance since it started (latency sample size).",
};

function Metric({
  icon,
  label,
  children,
  testId,
  tip,
  align = "left",
}: {
  icon: ReactNode;
  label: string;
  children: ReactNode;
  testId?: string;
  tip: string;
  align?: "left" | "center" | "right";
}) {
  return (
    <div className="metric">
      <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-muted">
        {icon}
        <Tip text={tip} align={align}>
          {label}
        </Tip>
      </div>
      <div data-testid={testId} className="mt-1 truncate font-mono text-lg font-semibold tabular-nums">
        {children}
      </div>
    </div>
  );
}

export function StatusBanner({ status }: { status: HealthStatus | null }) {
  if (!status) {
    return (
      <section data-testid="status-banner" aria-busy="true" className="panel animate-pulse p-6">
        <div className="h-10 w-1/3 rounded-lg bg-line/60" />
      </section>
    );
  }
  const tone = stateTone[status.pipeline_state] ?? "healthy";
  const live = status.live_metrics;
  return (
    <section data-testid="status-banner" aria-busy="false" className="overview">
      <div className="panorama">
        <Field breach={tone !== "healthy"} />
        <div className="shell headline">
          <div className="context">
            Model monitoring {import.meta.env.VITE_API_URL === "/demo" && <span>Simulated data</span>}
          </div>
          <h1>Mission Control</h1>
          <div className="vitals">
            <div className="relative" data-testid="model-badge" aria-live="polite">
              <AnimatePresence mode="wait">
                <motion.div
                  key={status.model_version ?? "none"}
                  initial={{ scale: 0.6, opacity: 0, rotate: -8 }}
                  animate={{ scale: 1, opacity: 1, rotate: 0 }}
                  exit={{ scale: 1.3, opacity: 0 }}
                  transition={{ type: "spring", stiffness: 260, damping: 18 }}
                  className="version"
                >
                  {status.model_version ?? "—"}
                </motion.div>
              </AnimatePresence>
            </div>
            <Tip text={TIPS.champion}>Active model</Tip>
            <Tip text={TIPS.state} icon={false}>
              <motion.span
                layout
                data-testid="state-pill"
                data-tone={tone}
                className={`chip text-sm ${toneClasses[tone]}`}
              >
                <span className="relative flex h-2 w-2">
                  {tone !== "healthy" && (
                    <span
                      className={`absolute inline-flex h-full w-full animate-pulse-ring rounded-full ${toneDot[tone]}`}
                    />
                  )}
                  <span className={`relative inline-flex h-2 w-2 rounded-full ${toneDot[tone]}`} />
                </span>
                {status.pipeline_state}
              </motion.span>
            </Tip>
            <Tip text={TIPS.redis} icon={false}>
              <span className={`chip ${status.redis === "up" ? "border-line text-muted" : toneClasses.drift}`}>
                Redis {status.redis}
              </span>
            </Tip>
            <Tip text={TIPS.served} icon={false}>
              {status.latency_ms.count.toLocaleString()} predictions
            </Tip>
          </div>
        </div>
      </div>
      <div className="shell metrics">
        <Metric icon={<ShieldCheck size={12} />} label="Validation F1" tip={TIPS.validation}>
          {fmt(status.validation_score)}
        </Metric>
        <Metric icon={<Gauge size={12} />} label="Live F1" testId="live-f1" tip={TIPS.liveF1}>
          {fmt(live.f1)}
        </Metric>
        <Metric icon={<Gauge size={12} />} label="Live acc" tip={TIPS.liveAcc} align="center">
          {live.accuracy === null ? "—" : `${(live.accuracy * 100).toFixed(1)}%`}
        </Metric>
        <Metric icon={<Timer size={12} />} label="p50 latency" testId="latency-p50" tip={TIPS.p50} align="center">
          {fmt(status.latency_ms.p50, status.latency_ms.p50 < 1 ? 2 : 1)}
          <span className="ml-0.5 text-xs text-muted">ms</span>
        </Metric>
        <Metric icon={<Timer size={12} />} label="p95 latency" testId="latency-p95" tip={TIPS.p95} align="right">
          {fmt(status.latency_ms.p95, status.latency_ms.p95 < 1 ? 2 : 1)}
          <span className="ml-0.5 text-xs text-muted">ms</span>
        </Metric>
        <Metric
          icon={status.lock.held ? <Lock size={12} /> : <LockOpen size={12} />}
          label="Retrain lock"
          testId="lock-status"
          tip={TIPS.lock}
          align="right"
        >
          {status.lock.held ? (
            <span className="text-retrain" title={status.lock.holder ?? ""}>
              Locked <span className="text-xs text-muted">{status.lock.ttl ? `${status.lock.ttl}s` : ""}</span>
            </span>
          ) : status.cooldown_remaining > 0 ? (
            <span className="text-drift">
              Cooldown <span className="text-xs text-muted">{status.cooldown_remaining.toFixed(0)}s</span>
            </span>
          ) : (
            <span className="text-healthy">Unlocked</span>
          )}
        </Metric>
      </div>
    </section>
  );
}
