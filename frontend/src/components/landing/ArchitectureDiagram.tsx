import { useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { X, Pause, Play, ArrowLeft, ArrowRight } from "lucide-react";
import gsap from "gsap";
import "./architecture.css";

const stages = [
  [
    "Client / Simulator",
    "Send a request",
    "A client or the built-in simulator sends one set of features to the prediction endpoint.",
    "POST /predict",
  ],
  [
    "Serving API",
    "Return a prediction",
    "The API reads the active model once per request. A prediction already in progress finishes on that version, even during a swap.",
    "In-memory inference",
  ],
  [
    "Mission Control",
    "Stream events",
    "The dashboard receives server-sent events and reconnects using the last event ID. Predictions do not wait for the dashboard.",
    "SSE /events/stream",
  ],
  [
    "Redis",
    "Queue features",
    "After responding, the API writes features to a Redis stream. The monitor reads them in windows of 200 predictions.",
    "XADD feature_stream",
  ],
  [
    "Drift monitor",
    "Test each window",
    "The monitor compares incoming features with their reference distributions. A breach starts training only if the cooldown has ended and the monitor acquires the lock.",
    "SET retraining_lock NX EX 600",
  ],
  [
    "Trainer",
    "Fit a challenger",
    "A separate container trains a candidate under CPU and memory limits. Docker removes the container when the job ends.",
    "2 CPUs · 2 GB RAM",
  ],
  [
    "Promotion gate",
    "Compare F1 scores",
    "Both models run on the same holdout data. If the challenger improves F1 by less than 0.03, the current model stays in service.",
    "ΔF1 ≥ 0.03",
  ],
  [
    "Model registry",
    "Publish a version",
    "The registry stores the approved model and refreshes the reference data. The API warms the new model before switching its active pointer. Older versions remain available for rollback.",
    "POST /internal/reload",
  ],
] as const;

// Small axonometric illustrations share a 2:1 projection.
function Slab({
  y = 0,
  h = 9,
  w = 40,
}: {
  y?: number;
  h?: number;
  w?: number;
}) {
  const a = w / 2;
  return (
    <g transform={`translate(0 ${y})`} strokeLinejoin="round">
      <path
        d={`M-${w} 0 0 ${a} ${w} 0 v${h} L0 ${a + h} -${w} ${h}Z`}
        fill="var(--shade)"
      />
      <path d={`M0 ${a} ${w} 0 v${h} L0 ${a + h}Z`} fill="var(--mid)" />
      <path d={`M-${w} 0 0 -${a} ${w} 0 0 ${a}Z`} fill="var(--face)" />
    </g>
  );
}
function Device({ id }: { id: number }) {
  return (
    <svg
      className="device"
      viewBox="-56 -54 112 108"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      {id === 0 && (
        <>
          <Slab y={13} h={5} w={44} />
          <g transform="matrix(1 .5 0 1 -6 -2)">
            <rect
              x="-31"
              y="-31"
              width="58"
              height="38"
              rx="3"
              fill="var(--mid)"
            />
            <rect
              x="-35"
              y="-29"
              width="58"
              height="39"
              rx="3"
              fill="var(--shade)"
            />
            <path d="M-25 -18l7 7-7 7m13 0H1" strokeWidth="2.6" />
          </g>
          <path d="M-4 11l21 10M-11 14l21 10M-16 17l21 10" strokeWidth="2" />
        </>
      )}
      {id === 1 && (
        <>
          {[10, -5, -20].map((y) => (
            <g key={y}>
              <Slab y={y} h={12} />
              <path d={`M-32 ${y + 10}l13 6`} strokeWidth="2.6" />
              <circle cx="31" cy={y + 10} r="1.7" fill="currentColor" />
            </g>
          ))}
          <path d="M-11 -20l11 -6 11 6-11 6Z" fill="currentColor" />
        </>
      )}
      {id === 2 && (
        <>
          <Slab y={24} w={25} h={4} />
          <path d="M-5 11v11l10 5V14" fill="var(--mid)" />
          <g transform="matrix(1 -.38 0 1 0 -9)">
            <rect
              x="-40"
              y="-26"
              width="76"
              height="48"
              rx="4"
              fill="var(--mid)"
            />
            <rect
              x="-36"
              y="-23"
              width="76"
              height="48"
              rx="4"
              fill="var(--shade)"
            />
            <path d="M-27 14V-14M-27 14H32" opacity=".55" />
            <path
              d="M-26 7l10 -3 6 -14 10 17 6 -6 9 3 14 -15"
              strokeWidth="2.7"
            />
          </g>
        </>
      )}
      {id === 3 && (
        <>
          {[13, -2, -17].map((y) => (
            <g key={y} transform={`translate(0 ${y})`}>
              <path d="M-34 0v10a34 14 0 0 0 68 0V0" fill="var(--mid)" />
              <ellipse rx="34" ry="14" fill="var(--face)" />
              <path d="M-23 15l4 1.5" strokeWidth="2.2" />
            </g>
          ))}
          <ellipse cy="-17" rx="13" ry="5" fill="currentColor" />
        </>
      )}
      {id === 4 && (
        <>
          <Slab y={16} h={5} />
          {[9, 19, 38, 50, 31, 14].map((h, i) => (
            <g key={i} transform={`translate(${i * 9 - 23} ${23 - i * 4})`}>
              <Slab y={-h} h={h} w={5} />
            </g>
          ))}
        </>
      )}
      {id === 5 && (
        <>
          <Slab y={8} h={8} />
          {[0, 1, 2, 3].map((n) => (
            <g
              key={n}
              transform={`rotate(${n * 90}) scale(1 .55)`}
              strokeWidth="2"
            >
              {[-12, -6, 0, 6, 12].map((x) => (
                <path key={x} d={`M${x} 29v9`} />
              ))}
            </g>
          ))}
          <Slab y={-9} h={15} w={27} />
          <Slab y={-17} w={14} h={6} />
        </>
      )}
      {id === 6 && (
        <>
          <Slab y={16} h={5} />
          <g transform="matrix(1 -.43 0 1 0 -6)">
            <path
              d="M-30 14v-42H22l7 6v42l-7 -6v-32H-22V20Z"
              fill="var(--mid)"
            />
            <path d="M-23 20v-42h52v42h-8v-34h-36v34Z" fill="var(--face)" />
            <path d="M-7 2l7 8L14 -6" strokeWidth="3.5" />
          </g>
        </>
      )}
      {id === 7 && (
        <>
          <Slab y={10} h={9} />
          <Slab y={-5} h={9} />
          <Slab y={-20} h={9} />
          <path
            d="M-24 -20l20 10m-12 -14 20 10m-12 -14 20 10"
            strokeWidth="2.4"
          />
          <path d="M12 -17v24l7 -9 7 3v-24Z" fill="currentColor" />
        </>
      )}
    </svg>
  );
}

const routes = [
  [0, 1, 1.1, "M172 98H518", "M46 110V146"],
  [1, 2, 1.6, "M642 98H988", "M46 212V248"],
  [
    1,
    3,
    2.4,
    "M531 128H468Q444 128 444 152V210Q444 242 412 242H148Q116 242 116 274V308",
    "M18 191H13Q5 191 5 199V405Q5 414 14 414H18",
  ],
  ...Array.from(
    { length: 4 },
    (_, i) =>
      [
        3 + i,
        4 + i,
        0.9,
        `M${172 + 232 * i} 366h120`,
        `M46 ${448 + 102 * i}v36`,
      ] as const,
  ),
  [
    7,
    1,
    2.6,
    "M1044 308V274Q1044 242 1012 242H748Q716 242 716 210V152Q716 128 692 128H629",
    "M46 855V857Q46 867 56 867H320Q332 867 332 855V146Q332 134 320 134H92Q84 134 84 142V154Q84 160 76 160H72",
  ],
] as const;

export function ArchitectureDiagram() {
  const [pinned, setPinned] = useState(false);
  const [index, setIndex] = useState(1);
  const [paused, setPaused] = useState(false);
  const [small, setSmall] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const copy = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  useEffect(() => {
    const ro = new ResizeObserver(([entry]) =>
      setSmall(entry.contentRect.width < 850),
    );
    ro.observe(root.current!);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const svg = root.current?.querySelector<SVGSVGElement>(".tracks");
    if (paused) svg?.pauseAnimations?.();
    else svg?.unpauseAnimations?.();
  }, [paused, small]);
  useEffect(() => {
    if (reduce) return;
    const ctx = gsap.context(() => {
      gsap.from(copy.current, {
        y: 5,
        opacity: 0,
        duration: 0.28,
        ease: "power2.out",
      });
    }, root);
    return () => ctx.revert();
  }, [index, reduce]);
  const positions = small
    ? [
        [46, 78],
        [46, 180],
        [46, 282],
        [46, 414],
        [46, 516],
        [46, 618],
        [46, 720],
        [46, 822],
      ]
    : [
        [116, 98],
        [580, 98],
        [1044, 98],
        [116, 366],
        [348, 366],
        [580, 366],
        [812, 366],
        [1044, 366],
      ];
  const [width, height] = small ? [340, 880] : [1160, 500];
  const [name, , description, code] = stages[index];
  const pos = (x: number, y: number) => ({
    left: (x / width) * 100 + "%",
    top: (y / height) * 100 + "%",
  });
  return (
    <div
      ref={root}
      className={
        "blueprint" + (small ? " compact" : "") + (paused ? " stopped" : "")
      }
    >
      <div className="drawing" style={{ aspectRatio: width + "/" + height }}>
        <div className="lane" style={pos(small ? 22 : 580, small ? 13 : 19)}>
          Hot serving path
        </div>
        <div className="lane" style={pos(small ? 22 : 580, small ? 355 : 273)}>
          Control plane
        </div>
        {!reduce && (
          <button
            type="button"
            className="flow-toggle"
            onClick={() => setPaused(!paused)}
            aria-label={paused ? "Resume flow" : "Pause flow"}
          >
            {paused ? <Play size={15} /> : <Pause size={15} />}
          </button>
        )}
        <svg
          className="tracks"
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
        >
          <defs>
            <marker
              id="flowArrow"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="7"
              markerHeight="7"
              orient="auto"
            >
              <path
                d="M1 1L9 5L1 9"
                fill="none"
                stroke="rgb(var(--muted))"
                strokeWidth="1.6"
              />
            </marker>
          </defs>
          {routes.map(([from, to, dur, wide, narrow]) => {
            const path = small ? narrow : wide;
            return (
              <g
                key={from + "-" + to}
                className={from === index || to === index ? "trace-active" : ""}
              >
                <path
                  d={path}
                  stroke="currentColor"
                  strokeWidth="1.6"
                  fill="none"
                  className="flow-dash"
                  markerEnd="url(#flowArrow)"
                />
                {!reduce && (
                  <circle r="3.6" fill="currentColor">
                    <animateMotion
                      dur={dur + "s"}
                      repeatCount="indefinite"
                      path={path}
                    />
                  </circle>
                )}
              </g>
            );
          })}
          {!small &&
            [
              ["POST /predict", 345, 81],
              ["SSE /events/stream", 815, 81],
              ["XADD feature_stream", 280, 226],
              ["POST /internal/reload", 880, 226],
            ].map(([label, x, y]) => (
              <text key={label} x={x} y={y} textAnchor="middle">
                {label}
              </text>
            ))}
        </svg>
        {stages.map(([title, sub], i) => (
          <button
            type="button"
            key={title}
            className="station"
            aria-pressed={index === i}
            style={pos(positions[i][0], positions[i][1])}
            onClick={() => {
              setIndex(i);
              setPinned(small);
            }}
          >
            <Device id={i} />
            <span>
              <strong>{title}</strong>
              <small>{sub}</small>
            </span>
          </button>
        ))}
      </div>
      <div className={pinned ? "inspection pinned" : "inspection"}>
        <div className="switch-stage">
          <button
            aria-label="Previous component"
            onClick={() => setIndex((index + 7) % 8)}
          >
            <ArrowLeft size={17} />
          </button>
          <span>0{index + 1} / 08</span>
          <button
            aria-label="Next component"
            onClick={() => setIndex((index + 1) % 8)}
          >
            <ArrowRight size={17} />
          </button>
          {pinned && (
            <button
              aria-label="Unpin details"
              className="unpin"
              onClick={() => setPinned(false)}
            >
              <X size={16} />
            </button>
          )}
        </div>
        <div ref={copy} aria-live="polite">
          <strong>{name}</strong>
          <p>{description}</p>
        </div>
        <code>{code}</code>
      </div>
    </div>
  );
}
