import { useReducedMotion } from "framer-motion";

type Node = { x: number; y: number; w: number; title: string; sub: string; tone: string };
const H = 66;

const HOT: Node[] = [
  { x: 40, y: 72, w: 170, title: "Client / Simulator", sub: "POST /predict", tone: "--muted" },
  { x: 330, y: 72, w: 220, title: "Serving API", sub: "in-RAM model · RLock swap", tone: "--accent" },
  { x: 770, y: 72, w: 190, title: "Mission Control", sub: "React · SSE live log", tone: "--accent-2" },
];
const CTRL: Node[] = [
  { x: 40, y: 318, w: 160, title: "Redis", sub: "streams · locks", tone: "--danger" },
  { x: 230, y: 318, w: 160, title: "Drift Monitor", sub: "KS · PSI windows", tone: "--drift" },
  { x: 420, y: 318, w: 160, title: "Trainer", sub: "DooD · 2GB · 2CPU", tone: "--retrain" },
  { x: 610, y: 318, w: 160, title: "Gate", sub: "champ vs challenger", tone: "--healthy" },
  { x: 800, y: 318, w: 160, title: "Model Registry", sub: "atomic os.replace", tone: "--swap" },
];

const FLOWS = [
  { id: "f-req", d: "M210,105 L330,105", dur: 1.1, tone: "--accent", label: { x: 270, y: 96, t: "~1 ms" } },
  { id: "f-sse", d: "M550,105 L770,105", dur: 1.6, tone: "--accent-2", label: { x: 660, y: 96, t: "SSE /events/stream" } },
  { id: "f-xadd", d: "M380,138 C380,230 120,220 120,318", dur: 2.4, tone: "--accent", label: { x: 205, y: 214, t: "XADD feature_stream (async)" } },
  { id: "f-c1", d: "M200,351 L230,351", dur: 0.9, tone: "--drift" },
  { id: "f-c2", d: "M390,351 L420,351", dur: 0.9, tone: "--retrain" },
  { id: "f-c3", d: "M580,351 L610,351", dur: 0.9, tone: "--healthy" },
  { id: "f-c4", d: "M770,351 L800,351", dur: 0.9, tone: "--swap" },
  { id: "f-reload", d: "M880,318 C880,220 520,240 500,138", dur: 2.6, tone: "--swap", label: { x: 735, y: 236, t: "POST /internal/reload" } },
];

function Box({ n }: { n: Node }) {
  return (
    <g>
      <rect x={n.x} y={n.y} width={n.w} height={H} rx="14" fill="rgb(var(--surface-2))" stroke={`rgb(var(${n.tone}) / 0.7)`} strokeWidth="1.5" />
      <rect x={n.x + 14} y={n.y + 16} width="4" height="34" rx="2" fill={`rgb(var(${n.tone}))`} />
      <text x={n.x + 28} y={n.y + 30} fontSize="15" fontWeight="650" fill="rgb(var(--ink))">
        {n.title}
      </text>
      <text x={n.x + 28} y={n.y + 50} fontSize="11" fill="rgb(var(--muted))" className="font-mono">
        {n.sub}
      </text>
    </g>
  );
}

export function ArchitectureDiagram() {
  const reduce = useReducedMotion();
  return (
    <div className="scroll-thin -mx-4 overflow-x-auto px-4 pb-2">
      <svg viewBox="0 0 1000 480" className="min-w-[760px]" role="img" aria-label="DriftGuard dual-plane architecture diagram">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill="rgb(var(--muted))" />
          </marker>
        </defs>
        {/* lanes */}
        <rect x="10" y="12" width="980" height="180" rx="22" fill="rgb(var(--accent) / 0.05)" stroke="rgb(var(--accent) / 0.35)" strokeDasharray="5 6" />
        <text x="34" y="44" fontSize="13" fontWeight="700" letterSpacing="2.5" fill="rgb(var(--accent))">
          HOT SERVING PATH
          <tspan dx="12" fontSize="12" fontWeight="400" letterSpacing="0" fill="rgb(var(--muted))">
            milliseconds · never blocks on training
          </tspan>
        </text>
        <rect x="10" y="256" width="980" height="212" rx="22" fill="rgb(var(--retrain) / 0.05)" stroke="rgb(var(--retrain) / 0.35)" strokeDasharray="5 6" />
        <text x="34" y="290" fontSize="13" fontWeight="700" letterSpacing="2.5" fill="rgb(var(--retrain))">
          ASYNCHRONOUS CONTROL PLANE
          <tspan dx="12" fontSize="12" fontWeight="400" letterSpacing="0" fill="rgb(var(--muted))">
            seconds · sandboxed compute
          </tspan>
        </text>

        {FLOWS.map((f) => (
          <g key={f.id}>
            <path id={f.id} d={f.d} fill="none" stroke={`rgb(var(${f.tone}) / 0.55)`} strokeWidth="2" className="flow-dash" markerEnd="url(#arrow)" />
            {f.label && (
              <text x={f.label.x} y={f.label.y} fontSize="11.5" textAnchor="middle" fill="rgb(var(--muted))" className="font-mono">
                {f.label.t}
              </text>
            )}
            {!reduce && (
              <circle r="4.5" fill={`rgb(var(${f.tone}))`}>
                <animateMotion dur={`${f.dur}s`} repeatCount="indefinite" path={f.d} />
              </circle>
            )}
          </g>
        ))}
        {[...HOT, ...CTRL].map((n) => (
          <Box key={n.title} n={n} />
        ))}
        <text x="500" y="440" fontSize="12" textAnchor="middle" fill="rgb(var(--muted))">
          drift breach → SET retraining_lock NX EX 600 → docker run (auto_remove) → gate on holdout F1 → promote → refresh baseline
        </text>
      </svg>
    </div>
  );
}
