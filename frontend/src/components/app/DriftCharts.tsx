import { BarChart3 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, type DriftMetrics } from "../../lib/api";
import { clock, fmtP } from "../../lib/format";
import { Tip } from "../ui/Tooltip";

const DRIFT_TIPS = {
  ks: "Two-sample Kolmogorov–Smirnov test: compares the whole distribution of this continuous feature in the live window against the reference (training) distribution.",
  psi: "Population Stability Index: measures how much the mix of categories / bins shifted between the reference and the live window.",
  D: "KS statistic D: the largest vertical gap between the reference and live cumulative distributions (0 = identical, 1 = completely separated).",
  p: "p-value: probability of seeing a gap this large if nothing had actually changed. Below the threshold → drift.",
  psiValue: "PSI value: < 0.10 stable · 0.10–0.25 warning · ≥ 0.25 significant shift (drift alert).",
  threshold: "Alert cutoff. KS uses α = 0.05 split across the 4 continuous features (Bonferroni → 0.0125 each) so clean traffic rarely raises false alarms; PSI alerts at ≥ 0.25.",
  verdict: "Result for the latest 200-prediction window: stable, warning (PSI only) or breach. Any breach starts the retraining safeguards.",
  hist: "Share of samples in each bin: reference (what the model was trained on) vs the latest live window. Bars pulling apart = covariate drift.",
  trend: "One point per 200-prediction window. KS p-values are on a log scale; points below the dashed threshold line are drift breaches.",
  feature: "Pick which input feature to inspect. amount/tenure/velocity/balance use KS; channel and hour use PSI.",
};

const P_FLOOR = 1e-12;
const axis = { stroke: "rgb(var(--muted))", fontSize: 11, tickLine: false, axisLine: { stroke: "rgb(var(--line))" } };
const tooltipStyle = {
  contentStyle: { background: "rgb(var(--surface))", border: "1px solid rgb(var(--line))", borderRadius: 12, fontSize: 12 },
  labelStyle: { color: "rgb(var(--muted))" },
  itemStyle: { color: "rgb(var(--ink))" },
};

export function DriftCharts({ refreshKey = 0 }: { refreshKey?: number }) {
  const [feature, setFeature] = useState<string>("amount");
  const [data, setData] = useState<DriftMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .drift(feature)
      .then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [feature, refreshKey]);

  const isKs = data?.method === "ks";
  const hist = useMemo(
    () => (data?.histogram ? data.histogram.bins.map((b, i) => ({ bin: b, reference: data.histogram!.ref[i], live: data.histogram!.live[i] })) : []),
    [data],
  );
  const trend = useMemo(
    () => (data?.trend ?? []).map((p) => ({ ...p, t: clock(p.ts), v: isKs ? Math.max(p.value, P_FLOOR) : p.value })),
    [data, isKs],
  );
  const latest = data?.latest;

  return (
    <section data-testid="drift-panel" className="panel flex h-full flex-col p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="panel-title">
          <BarChart3 size={14} /> Statistical Drift
        </h2>
        <div className="flex items-center gap-2">
          <Tip text={isKs ? DRIFT_TIPS.ks : DRIFT_TIPS.psi} align="right">
            <span data-testid="drift-method" className="chip border-line font-mono text-muted">
              {isKs ? "KS test · p-value" : "PSI"}
            </span>
          </Tip>
          <Tip text={DRIFT_TIPS.feature} align="right" icon={false}>
          <select data-testid="feature-select" aria-label="Feature" className="field w-auto py-1.5 font-mono" value={feature} onChange={(e) => setFeature(e.target.value)}>
            {(data?.features ?? ["amount"]).map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
          </Tip>
        </div>
      </div>

      {latest && (
        <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 font-mono text-xs text-muted">
          <Tip text={isKs ? DRIFT_TIPS.D : DRIFT_TIPS.psiValue}>
            <span>
              {isKs ? "D" : "PSI"} = <b className="text-ink">{latest.statistic.toFixed(3)}</b>
            </span>
          </Tip>
          {isKs && (
            <Tip text={DRIFT_TIPS.p}>
              <span>
                p = <b className={latest.breached ? "text-drift" : "text-ink"}>{fmtP(latest.p_value)}</b>
              </span>
            </Tip>
          )}
          <Tip text={DRIFT_TIPS.threshold}>
            <span>
              threshold {isKs ? "p <" : "≥"} <b className="text-ink">{isKs ? fmtP(data!.threshold) : data!.threshold}</b>
            </span>
          </Tip>
          <Tip text={DRIFT_TIPS.verdict}>
            <span className={latest.breached ? "text-drift" : latest.severity === "warning" ? "text-drift/80" : "text-healthy"}>
              {latest.breached ? "● breach" : latest.severity === "warning" ? "● warning" : "● stable"}
            </span>
          </Tip>
        </div>
      )}
      {error && <p className="mt-3 text-xs text-danger">{error}</p>}

      {!data?.histogram ? (
        <div className="mt-6 grid flex-1 place-items-center rounded-xl border border-dashed border-line py-16 text-sm text-muted">
          Waiting for the first window of {200} predictions…
        </div>
      ) : (
        <div className="mt-4 grid flex-1 gap-4 xl:grid-cols-2">
          <div data-testid="drift-histogram" className="flex min-h-[280px] flex-col rounded-xl border border-line/60 bg-bg/30 p-3">
            <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-muted">
              <Tip text={DRIFT_TIPS.hist}>Baseline vs live distribution</Tip>
            </div>
            <div className="min-h-[230px] flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={hist} barGap={-6} barCategoryGap="12%">
                <CartesianGrid vertical={false} stroke="rgb(var(--line))" strokeDasharray="3 5" />
                <XAxis dataKey="bin" {...axis} interval="preserveStartEnd" minTickGap={18} />
                <YAxis {...axis} width={36} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
                <Tooltip {...tooltipStyle} formatter={(v: number) => `${(v * 100).toFixed(1)}%`} cursor={{ fill: "rgb(var(--line) / 0.35)" }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="reference" fill="rgb(var(--accent))" fillOpacity={0.55} radius={[4, 4, 0, 0]} isAnimationActive />
                <Bar dataKey="live" fill="rgb(var(--drift))" fillOpacity={0.7} radius={[4, 4, 0, 0]} isAnimationActive />
              </BarChart>
            </ResponsiveContainer>
            </div>
          </div>
          <div data-testid="drift-trend" className="flex min-h-[280px] flex-col rounded-xl border border-line/60 bg-bg/30 p-3">
            <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-muted">
              <Tip text={DRIFT_TIPS.trend}>Rolling {isKs ? "KS p-value (log)" : "PSI"} per window</Tip>
            </div>
            <div className="min-h-[230px] flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trend}>
                <CartesianGrid vertical={false} stroke="rgb(var(--line))" strokeDasharray="3 5" />
                <XAxis dataKey="t" {...axis} minTickGap={24} />
                <YAxis
                  {...axis}
                  width={44}
                  scale={isKs ? "log" : "auto"}
                  domain={isKs ? [P_FLOOR, 1] : [0, "auto"]}
                  allowDataOverflow
                  tickFormatter={(v: number) => (isKs ? (v >= 0.01 ? String(v) : v.toExponential(0)) : v.toFixed(2))}
                />
                <Tooltip {...tooltipStyle} formatter={(v: number) => (isKs ? fmtP(v) : v.toFixed(3))} />
                <ReferenceLine
                  y={data.threshold}
                  stroke="rgb(var(--danger))"
                  strokeDasharray="6 4"
                  strokeWidth={1.5}
                  label={{ value: "threshold", position: "insideTopRight", fill: "rgb(var(--danger))", fontSize: 10 }}
                />
                <Line
                  type="monotone"
                  dataKey="v"
                  name={isKs ? "p-value" : "PSI"}
                  stroke="rgb(var(--accent))"
                  strokeWidth={2.2}
                  dot={(props: { cx?: number; cy?: number; payload?: { breached: boolean }; index?: number }) => (
                    <circle
                      key={props.index}
                      cx={props.cx}
                      cy={props.cy}
                      r={3.5}
                      fill={props.payload?.breached ? "rgb(var(--drift))" : "rgb(var(--accent))"}
                      stroke="rgb(var(--surface))"
                      strokeWidth={1.5}
                    />
                  )}
                  isAnimationActive
                />
              </LineChart>
            </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
