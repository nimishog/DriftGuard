import { Play, SlidersHorizontal, Sliders, Target } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type PredictRequest, type PredictResponse, type HealthStatus, type SimMode } from "../../lib/api";

const PRESETS: { id: string; mode: SimMode; n: number; title: string; sub: string; tone: string }[] = [
  {
    id: "btn-normal",
    mode: "normal",
    n: 200,
    title: "Normal batch",
    sub: "200 samples · baseline",
    tone: "healthy",
  },
  {
    id: "btn-moderate",
    mode: "moderate",
    n: 400,
    title: "Moderate drift",
    sub: "400 samples · +0.6σ",
    tone: "drift",
  },
  {
    id: "btn-severe",
    mode: "severe",
    n: 400,
    title: "Severe drift",
    sub: "400 samples · +1.5σ & concept",
    tone: "danger",
  },
];

const DEFAULT_ROW: PredictRequest = {
  amount: 100,
  tenure: 36,
  velocity: 5,
  balance: 2000,
  channel: "web",
  hour: 12,
};

export function SimulatorPanel({
  onSimulated,
  status,
}: {
  status?: HealthStatus | null;
  onSimulated?: () => void;
}) {
  const running = status && status.pipeline_state !== "Healthy";
  const [mode, setMode] = useState("Presets");
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [shift, setShift] = useState(1.0);
  const [scale, setScale] = useState(1.0);
  const [concept, setConcept] = useState(false);
  const [row, setRow] = useState<PredictRequest>(DEFAULT_ROW);
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function fire(id: string, body: Parameters<typeof api.simulate>[0]) {
    setBusy(id);
    setMsg(null);
    try {
      const r = await api.simulate(body);
      setMsg(
        `Sent ${r.n} samples (μ${r.mean_shift! >= 0 ? "+" : ""}${r.mean_shift}σ, σ×${r.var_scale}${r.regime === "f2" ? ", concept f₂" : ""})`,
      );
      onSimulated?.();
    } catch (e) {
      setMsg(`Failed: ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  }

  async function predict(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      setResult(await api.predict(row));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const num = (k: keyof PredictRequest) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setRow({ ...row, [k]: Number(e.target.value) });

  return (
    <section className="panel sim">
      <h2 className="panel-title">
        <SlidersHorizontal size={18} />
        Traffic simulator
      </h2>
      <div className="switcher">
        {["Presets", "Custom", "Predict"].map((name) => (
          <button
            key={name}
            aria-pressed={name === mode}
            onClick={() => {
              setMode(name);
              setMsg(null);
            }}
          >
            {name === "Custom" ? <Sliders size={13} /> : name === "Predict" ? <Target size={14} /> : null}
            {name}
          </button>
        ))}
      </div>
      <div className="presets" hidden={mode !== "Presets"}>
        {PRESETS.map((p, i) => (
          <button
            key={p.id}
            data-testid={p.id}
            disabled={busy !== null || !!running}
            onClick={() => fire(p.id, { mode: p.mode, n: p.n })}
            className="group flex items-center gap-3 rounded-xl border border-line bg-bg/40 p-3 text-left transition hover:-translate-y-0.5 disabled:opacity-50"
            style={{ ["--t" as string]: `var(--${p.tone})` }}
          >
            <svg viewBox="0 0 46 34" width="46" aria-hidden="true" className="mini">
              {Array.from({ length: 13 }, (_, n) => {
                const height = 3 + 24 * Math.exp(-(((n - 5 - i * 1.65) / (2.45 + i * 0.36)) ** 2));
                return (
                  <rect
                    key={n}
                    width="2.2"
                    rx="1"
                    height={height}
                    x={n * 3.5}
                    y={30 - height}
                    fill="currentColor"
                    opacity={0.45 + height / 50}
                  />
                );
              })}
            </svg>
            <span className="flex-1">
              <span className="block text-sm font-semibold">{p.title}</span>
              <span className="block font-mono text-[11px] text-muted">{p.sub}</span>
            </span>
            <Play size={16} className="text-muted transition group-hover:text-ink" />
          </button>
        ))}
      </div>

      <div hidden={mode !== "Custom"} className="custom">
        <div className="flex items-center justify-between text-xs">
          <label htmlFor="mean-shift" className="font-medium text-muted">
            Mean shift
          </label>
          <span className="font-mono text-ink">
            {shift >= 0 ? "+" : ""}
            {shift.toFixed(1)}σ
          </span>
        </div>
        <input
          id="mean-shift"
          data-testid="slider-mean-shift"
          type="range"
          min={-3}
          max={3}
          step={0.1}
          value={shift}
          onChange={(e) => setShift(Number(e.target.value))}
          className="mt-2"
        />
        <div className="mt-4 flex items-center justify-between text-xs">
          <label htmlFor="var-scale" className="font-medium text-muted">
            Variance scaling
          </label>
          <span className="font-mono text-ink">σ×{scale.toFixed(1)}</span>
        </div>
        <input
          id="var-scale"
          data-testid="slider-var-scale"
          type="range"
          min={0.5}
          max={3}
          step={0.1}
          value={scale}
          onChange={(e) => setScale(Number(e.target.value))}
          className="mt-2"
        />
        <label className="mt-4 flex cursor-pointer items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={concept}
            onChange={(e) => setConcept(e.target.checked)}
            className="accent-[rgb(var(--accent))]"
          />
          Also flip the decision boundary (concept drift f₂)
        </label>
        <button
          data-testid="btn-custom"
          disabled={busy !== null || !!running}
          onClick={() =>
            fire("btn-custom", {
              mode: concept ? "severe" : "moderate",
              n: 400,
              mean_shift: shift,
              var_scale: scale,
            })
          }
          className="btn-ghost mt-4 w-full"
        >
          Inject custom batch (400)
        </button>
      </div>
      {mode !== "Predict" && (msg || running) && (
        <div role="status" className="feedback">
          {running ? (
            <>
              <span className="animate-pulse" />
              {status.pipeline_state} · Serving {status.model_version}
            </>
          ) : (
            msg
          )}
        </div>
      )}

      <form hidden={mode !== "Predict"} onSubmit={predict} className="mt-5 border-t border-line/70 pt-4">
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">Try a single prediction</h3>
        <div className="grid grid-cols-3 gap-2">
          {(["amount", "tenure", "velocity", "balance"] as const).map((k) => (
            <div key={k}>
              <label className="label" htmlFor={`f-${k}`}>
                {k}
              </label>
              <input
                id={`f-${k}`}
                type="number"
                step="any"
                className="field font-mono"
                value={row[k]}
                onChange={num(k)}
              />
            </div>
          ))}
          <div>
            <label className="label" htmlFor="f-channel">
              channel
            </label>
            <select
              id="f-channel"
              className="field"
              value={row.channel}
              onChange={(e) => setRow({ ...row, channel: e.target.value as PredictRequest["channel"] })}
            >
              {["web", "mobile", "pos", "atm"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="f-hour">
              hour
            </label>
            <input
              id="f-hour"
              type="number"
              min={0}
              max={23}
              className="field font-mono"
              value={row.hour}
              onChange={num("hour")}
            />
          </div>
        </div>
        <button data-testid="predict-submit" type="submit" className="btn-primary mt-3 w-full">
          Predict
        </button>
        {result && (
          <div
            data-testid="predict-result"
            className="mt-3 flex items-center justify-between rounded-xl border border-line bg-bg/40 px-3 py-2.5 font-mono text-xs"
          >
            <span>
              class <b className={result.prediction ? "text-drift" : "text-healthy"}>{result.prediction}</b>
            </span>
            <span>
              p=<b className="text-ink">{result.probability.toFixed(2)}</b>
            </span>
            <span className="text-accent">{result.model_version}</span>
            <span className="text-muted">{result.latency_ms.toFixed(2)} ms</span>
          </div>
        )}
        {error && <p className="mt-2 text-xs text-danger">{error}</p>}
      </form>
    </section>
  );
}
