import { Pause, Play } from "lucide-react";
import { useReducedMotion } from "framer-motion";
import { memo, useEffect, useRef, useState } from "react";
import { stateTone, toneClasses, toneDot } from "../../lib/format";
import type { PipelineState } from "../../lib/api";

/** Looping illustration of the self-healing cycle: live distribution drifts away from the
 *  baseline, KS distance grows, a retrain fires and the baseline is refreshed. */
const W = 520;
const H = 260;
const PHASES: { state: PipelineState; dur: number }[] = [
  { state: "Healthy", dur: 1.6 },
  { state: "Drift Detected", dur: 2.4 },
  { state: "Retraining", dur: 1.6 },
  { state: "Hot-Swapping", dur: 1.2 },
  { state: "Healthy", dur: 1.8 },
];
const TOTAL = PHASES.reduce((s, p) => s + p.dur, 0);
const ease = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);

function pdfPath(mu: number, sd: number) {
  const pts: string[] = [];
  const xmin = -4,
    xmax = 6.5;
  for (let i = 0; i <= 90; i++) {
    const x = xmin + ((xmax - xmin) * i) / 90;
    const y = Math.exp(-0.5 * ((x - mu) / sd) ** 2) / sd;
    pts.push(`${((x - xmin) / (xmax - xmin)) * W},${H - 26 - y * 175}`);
  }
  return `M${pts.join(" L")}`;
}

// KS distance between N(0,s1) and N(mu,s2), approximated on a grid
function ksD(mu: number, s1: number, s2: number) {
  const cdf = (x: number, m: number, s: number) =>
    0.5 * (1 + Math.tanh(0.7978845608 * ((x - m) / s) * (1 + 0.044715 * ((x - m) / s) ** 2)));
  let d = 0;
  for (let x = -5; x <= 8; x += 0.05) d = Math.max(d, Math.abs(cdf(x, 0, s1) - cdf(x, mu, s2)));
  return d;
}

function frame(t: number) {
  let acc = 0;
  for (let i = 0; i < PHASES.length; i++) {
    const p = PHASES[i];
    if (t < acc + p.dur) {
      const k = ease((t - acc) / p.dur);
      const SHIFT = 1.9;
      switch (i) {
        case 0:
          return { phase: i, base: 0, live: 0, sd: 1 };
        case 1:
          return { phase: i, base: 0, live: SHIFT * k, sd: 1 + 0.35 * k };
        case 2:
          return { phase: i, base: 0, live: SHIFT, sd: 1.35 };
        case 3:
          return { phase: i, base: SHIFT * k, live: SHIFT, sd: 1.35 };
        default:
          return { phase: i, base: SHIFT * (1 - k), live: SHIFT * (1 - k), sd: 1.35 - 0.35 * k };
      }
    }
    acc += p.dur;
  }
  return { phase: 0, base: 0, live: 0, sd: 1 };
}

// An engraved field behind the two original statistical traces.
const Contours = memo(function Contours() {
  return (
    <g fill="none" stroke="var(--signal)" strokeWidth=".85">
      {Array.from({ length: 80 }, (_, i) => {
        const u = i / 79;
        const pts = Array.from({ length: 181 }, (_, j) => {
          const x = j * 4 - 100;
          const bell = (center: number, s: number) => Math.exp(-0.5 * ((x - center) / s) ** 2);
          const y =
            232 -
            61 * u -
            (166 - 65 * u + 48 * Math.sin(u * 5)) * bell(198 + 170 * u, 48 + 22 * u) -
            56 * Math.sin(u * Math.PI) * bell(80 - 60 * u, 50) -
            76 * (1 - u) * bell(452 - 40 * u, 60) +
            14 * Math.sin(x / 45 + u * 5);
          return x + "," + y.toFixed(2);
        });
        return <polyline key={i} points={pts.join(" ")} opacity={0.92 - 0.45 * u} />;
      })}
    </g>
  );
});
export function DriftVisual() {
  const reduce = useReducedMotion();
  const [t, setT] = useState(reduce ? 3.4 : 0); // static frame: mid-drift
  const [paused, setPaused] = useState(false);
  const start = useRef<number | null>(null);
  useEffect(() => {
    if (reduce || paused) return;
    let raf = 0;
    const loop = (now: number) => {
      if (start.current === null) start.current = now - t * 1000;
      setT(((now - start.current) / 1000) % TOTAL);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [reduce, paused]);

  const f = frame(t);
  const state = PHASES[f.phase].state;
  const tone = stateTone[state];
  const d = ksD(f.live - f.base, f.phase >= 3 ? f.sd : 1, f.sd);
  const breached = d > 0.15;
  const liveColor = breached ? "rgb(var(--drift))" : "rgb(var(--healthy))";

  return (
    <div className="instrument">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          {!reduce && (
            <button
              className="playback"
              type="button"
              aria-label={paused ? "Resume drift cycle" : "Pause drift cycle"}
              onClick={() => {
                start.current = null;
                setPaused(!paused);
              }}
            >
              {paused ? <Play size={14} /> : <Pause size={14} />}
            </button>
          )}
          <span className="figure">Drift cycle</span>
          <span className={`chip ${toneClasses[tone]}`}>
            <span className="relative flex h-2 w-2">
              <span
                className={`absolute inline-flex h-full w-full animate-pulse-ring rounded-full ${toneDot[tone]}`}
              />
              <span className={`relative inline-flex h-2 w-2 rounded-full ${toneDot[tone]}`} />
            </span>
            {state}
          </span>
        </div>
        <span className="font-mono text-xs text-muted">
          KS D = <span className={breached ? "text-drift" : "text-healthy"}>{d.toFixed(2)}</span>
        </span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        role="img"
        aria-label="Baseline vs live feature distribution drifting and being corrected"
      >
        <defs>
          <pattern id="dots" width="10" height="10" patternUnits="userSpaceOnUse">
            <circle cx="5" cy="5" r=".65" fill="rgb(var(--muted))" opacity=".35" />
          </pattern>
          <linearGradient id="fade">
            <stop stopColor="white" stopOpacity="0" />
            <stop offset=".13" stopColor="white" />
            <stop offset=".88" stopColor="white" />
            <stop offset="1" stopColor="white" stopOpacity="0" />
          </linearGradient>
          <mask id="edge">
            <rect width="520" height="260" fill="url(#fade)" />
          </mask>
          <linearGradient id="fill-base" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="rgb(var(--accent))" stopOpacity="0.35" />
            <stop offset="1" stopColor="rgb(var(--accent))" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="fill-live" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={liveColor} stopOpacity="0.3" />
            <stop offset="1" stopColor={liveColor} stopOpacity="0" />
          </linearGradient>
        </defs>
        <rect width="520" y="20" height="215" fill="url(#dots)" />
        {[
          [5, 23],
          [515, 23],
          [5, 234],
          [515, 234],
        ].map(([x, y]) => (
          <path className="registration" key={x + "-" + y} d={`M${x - 4} ${y}h8m-4 -4v8`} stroke="currentColor" />
        ))}
        {[0.25, 0.5, 0.75].map((y) => (
          <line
            key={y}
            x1="0"
            x2={W}
            y1={H * y}
            y2={H * y}
            stroke="rgb(var(--line))"
            strokeDasharray="3 6"
            strokeWidth="1"
          />
        ))}
        <line x1="0" x2={W} y1={H - 26} y2={H - 26} stroke="rgb(var(--line))" />
        <g mask="url(#edge)">
          <g transform={`translate(${(f.live - f.base) * 17} 0)`}>
            <Contours />
          </g>
        </g>
        <path
          d={`${pdfPath(f.base, f.phase >= 3 ? f.sd : 1)} L${W},${H - 26} L0,${H - 26} Z`}
          fill="url(#fill-base)"
        />
        <path
          d={pdfPath(f.base, f.phase >= 3 ? f.sd : 1)}
          fill="none"
          stroke="rgb(var(--accent))"
          strokeWidth="2.5"
        />
        <path d={`${pdfPath(f.live, f.sd)} L${W},${H - 26} L0,${H - 26} Z`} fill="url(#fill-live)" />
        <path
          d={pdfPath(f.live, f.sd)}
          fill="none"
          stroke={liveColor}
          strokeWidth="2.5"
          strokeDasharray={breached ? "7 5" : undefined}
        />
        <circle
          cx={((f.live + 4) * W) / 10.5}
          cy={234 - 175 / f.sd}
          r="4.5"
          stroke="rgb(var(--bg))"
          strokeWidth={2}
          fill={liveColor}
        />
        <text x="12" y={H - 8} className="fill-muted font-mono" fontSize="11">
          feature: amount
        </text>
        <g fontSize="11" className="font-mono">
          <rect x={W - 186} y="8" width="10" height="3" rx="1.5" fill="rgb(var(--accent))" />
          <text x={W - 170} y="13" className="fill-muted">
            reference
          </text>
          <rect x={W - 98} y="8" width="10" height="3" rx="1.5" fill={liveColor} />
          <text x={W - 82} y="13" className="fill-muted">
            live window
          </text>
        </g>
      </svg>
      <div className="mt-3 grid grid-cols-5 gap-1.5">
        {["Serve", "Detect", "Retrain", "Swap", "Healed"].map((label, i) => (
          <button
            key={label}
            className="phase"
            type="button"
            aria-pressed={i === f.phase}
            onClick={() => {
              setPaused(true);
              start.current = null;
              setT(PHASES.slice(0, i).reduce((sum, p) => sum + p.dur, 0) + PHASES[i].dur * 0.73);
            }}
          >
            <div
              className={`h-1 rounded-full transition-colors duration-300 ${i <= f.phase ? "bg-accent" : "bg-line"}`}
            />
            <div
              className={`mt-1.5 text-[10px] font-medium uppercase tracking-wider ${i === f.phase ? "text-ink" : "text-muted"}`}
            >
              {label}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
