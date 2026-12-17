import { Field } from "../components/Field";
import { Trace } from "../components/landing/Trace";
import { gsap } from "gsap";
import { Menu, X, ArrowUpRight } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Activity, ArrowRight, Boxes, Cloud, Github, Scale, Undo2, Zap, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import bench from "../data/benchmarks.json";
import { ArchitectureDiagram } from "../components/landing/ArchitectureDiagram";
import { DriftVisual } from "../components/landing/DriftVisual";
import { CountUp } from "../components/ui/CountUp";
import { Logo } from "../components/ui/Logo";
import { Reveal } from "../components/ui/Reveal";
import { ThemeToggle } from "../components/ui/ThemeToggle";

const GITHUB_URL =
  (import.meta.env.VITE_GITHUB_URL as string | undefined) ?? "https://github.com/nimishog/DriftGuard";

/* ------------------------------------------------------------------ nav */
function Nav() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.from("nav > *", { y: -10, opacity: 0, duration: 0.55, stagger: 0.08, ease: "power3.out" });
      gsap.from(".registration", {
        scale: 0,
        transformOrigin: "center",
        stagger: 0.08,
        delay: 0.7,
        duration: 0.6,
        ease: "back.out(2)",
      });
      const progress = gsap.quickTo(".reading", "scaleX", { duration: 0.22, ease: "power2.out" });
      const update = () => progress(scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight));
      window.addEventListener("scroll", update, { passive: true });
      update();
      return () => window.removeEventListener("scroll", update);
    });
    return () => mm.revert();
  }, []);
  return (
    <header className="sticky top-0 z-40 border-b border-line/60 bg-bg/70 backdrop-blur-xl">
      <nav className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link to="/" aria-label="DriftGuard home">
          <Logo />
        </Link>
        <div className="links hidden items-center gap-7 text-sm text-muted lg:flex">
          <a href="#architecture" className="hover:text-ink">
            Architecture
          </a>
          <a href="#features" className="hover:text-ink">
            Features
          </a>
          <a href="#how" className="hover:text-ink">
            How it works
          </a>
          <a href="#benchmarks" className="hover:text-ink">
            Benchmarks
          </a>
        </div>
        <div className="flex items-center gap-2">
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Source code (opens in a new tab)"
            className="hidden h-9 w-9 place-items-center rounded-lg border border-line bg-surface/60 text-muted hover:text-ink sm:grid"
          >
            <Github size={16} />
          </a>
          <ThemeToggle />
          <Link to="/app" data-testid="cta-launch" className="btn-primary hidden px-3.5 py-2 sm:inline-flex">
            Launch app <ArrowUpRight size={16} />
          </Link>
          <button
            className="lg:hidden p-2"
            aria-label="Toggle navigation"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <Menu />}
          </button>
        </div>
      </nav>
      {open && (
        <div className="lg:hidden grid px-6 pb-5 bg-bg">
          {["Architecture", "Features", "How it works", "Benchmarks"].map((x, i) => (
            <a
              key={x}
              className="border-t border-line py-3"
              href={"#" + ["architecture", "features", "how", "benchmarks"][i]}
              onClick={() => setOpen(false)}
            >
              {x}
            </a>
          ))}
        </div>
      )}
      <div className="reading" />
    </header>
  );
}

/* ------------------------------------------------------------------ hero */
const HEADLINE = ["Models", "that", "heal", "themselves."];

function Hero() {
  const reduce = useReducedMotion();
  return (
    <section className="hero">
      <Field />
      <div className="mx-auto max-w-7xl px-4 sm:px-6 stage">
        <div>
          <Reveal>
            <span className="kicker">
              <Activity size={16} /> Continuous training for ML models
            </span>
          </Reveal>
          <h1>
            {HEADLINE.map((w, i) => (
              <span key={w}>
                <motion.span
                  className={`inline-block ${i >= 2 ? "script" : ""}`}
                  initial={reduce ? false : { opacity: 0, y: 28, filter: "blur(8px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  transition={{ delay: 0.15 + i * 0.12, duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                >
                  {w}
                </motion.span>
                {i < HEADLINE.length - 1 ? " " : ""}
              </span>
            ))}
          </h1>
          <Reveal delay={0.55}>
            <p className="intro">
              When input data shifts, DriftGuard trains a replacement and compares it with the live model. Only a
              better model goes live, with zero-downtime hot-swaps.
            </p>
          </Reveal>
          <Reveal delay={0.7} className="mt-9 flex flex-wrap items-center gap-3">
            <Link to="/app" data-testid="cta-launch" className="btn-primary px-5 py-3 text-[15px]">
              Mission Control <ArrowRight size={17} />
            </Link>
            <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="btn-ghost px-5 py-3 text-[15px]">
              <Github size={17} /> GitHub <ArrowUpRight size={14} />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </Reveal>
          <Reveal delay={0.85} className="fine">
            <span>Open source</span>
            <span>Self-hosted</span>
            <span>Docker Compose</span>
          </Reveal>
        </div>
        <Reveal delay={0.3} y={40}>
          <DriftVisual />
        </Reveal>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------- architecture */
function Architecture() {
  return (
    <section
      id="architecture"
      data-testid="architecture"
      className="mx-auto max-w-7xl scroll-mt-20 px-4 py-20 sm:px-6"
    >
      <Reveal className="archHeading mb-12">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">Architecture</p>
        <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
          How a model <em>updates</em>
        </h2>
        <p className="mt-4 text-muted">
          The API keeps serving predictions while a separate process checks for drift and trains a replacement. Select a component to follow the handoff.
        </p>
      </Reveal>
      <Reveal>
        <ArchitectureDiagram />
      </Reveal>
    </section>
  );
}

/* -------------------------------------------------------------- features */
const FEATURES: { icon: LucideIcon; title: string; body: string; chip: string; tone: string }[] = [
  {
    icon: Zap,
    title: "Zero-Downtime Hot-Swap",
    body: "The new model is deserialised and warmed up outside any lock; an RLock guards only the reference swap. In-flight requests finish on the old object.",
    chip: "0 failed requests mid-swap",
    tone: "accent",
  },
  {
    icon: Activity,
    title: "KS + PSI Drift Detection",
    body: "Two-sample Kolmogorov–Smirnov per continuous feature with a Bonferroni-corrected family-wise α, PSI for categorical and binned features.",
    chip: "α = 0.05 · PSI ≥ 0.25",
    tone: "drift",
  },
  {
    icon: Boxes,
    title: "Docker-out-of-Docker Trainer",
    body: "The monitor spawns a sibling trainer container through the host socket with hard memory and CPU caps and auto-removal — no orphans, no starved hot path.",
    chip: "2 GB · 2 CPU · auto_remove",
    tone: "retrain",
  },
  {
    icon: Scale,
    title: "Champion-Challenger Gate",
    body: "Both models are scored on the same holdout from the drifted window. The challenger ships only if it beats the champion's F1 by a calibrated margin.",
    chip: "promote iff ΔF1 ≥ 0.03",
    tone: "healthy",
  },
  {
    icon: Undo2,
    title: "One-Click Rollback",
    body: "Every artifact is immutable. Rolling back reuses the same atomic swap, flips the live Redis pointer and survives an API restart.",
    chip: "atomic os.replace()",
    tone: "swap",
  },
  {
    icon: Cloud,
    title: "Near-$0 Cloud Mode",
    body: "StorageAdapter and RetrainTriggerAdapter swap volumes for Cloudflare R2, the trainer for GitHub Actions and Redis for Upstash — same code, scale-to-zero.",
    chip: "Cloud Run · R2 · Upstash",
    tone: "accent-2",
  },
];

function Features() {
  return (
    <section id="features" data-testid="features" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-20 sm:px-6">
      <Reveal className="mb-12 max-w-2xl">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">Features</p>
        <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
          Safeguards for <em>live traffic</em>
        </h2>
        <p className="mt-4 text-muted">
          Explore how the system isolates training, checks each candidate and restores earlier versions.
        </p>
      </Reveal>
      <div className="feature-list">
        {FEATURES.map((f, i) => (
          <Reveal key={f.title} delay={i * 0.07} className="h-full">
            <motion.article
              data-testid="feature-card"
              whileHover={{ y: -6 }}
              transition={{ type: "spring", stiffness: 300, damping: 22 }}
              className="panel glow-border flex h-full flex-col p-6"
            >
              <div
                className="mb-5 grid h-11 w-11 place-items-center rounded-xl border"
                style={{
                  color: `rgb(var(--${f.tone}))`,
                  borderColor: `rgb(var(--${f.tone}) / 0.35)`,
                  background: `rgb(var(--${f.tone}) / 0.1)`,
                }}
              >
                <f.icon size={22} />
                <Trace index={i} />
                <span className="index">0{i + 1}</span>
              </div>
              <h3 className="text-lg font-semibold tracking-tight">{f.title}</h3>
              <p className="mt-2 flex-1 text-sm leading-relaxed text-muted">{f.body}</p>
              <span className="mt-5 self-start rounded-md border border-line bg-bg/50 px-2.5 py-1 font-mono text-[11px] text-muted">
                {f.chip}
              </span>
            </motion.article>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------- how it works */
const PATHS = [
  {
    key: "A",
    name: "Hot serving",
    tone: "accent",
    steps: [
      ["POST /predict", "A client or the simulator sends a feature vector."],
      [
        "In-RAM inference",
        "The active model reference is read once; a compiled numpy scorer answers in about a millisecond.",
      ],
      ["Respond with version", "Prediction, probability and the serving model_version go straight back."],
      [
        "Log asynchronously",
        "A BackgroundTask XADDs features to feature_stream (MAXLEN ~10k). Redis down? Logged, swallowed, still serving.",
      ],
    ],
  },
  {
    key: "B",
    name: "Drift → retrain",
    tone: "retrain",
    steps: [
      [
        "Window the stream",
        "The monitor reads feature_stream through a consumer group and archives every 200-sample window.",
      ],
      [
        "Test every feature",
        "KS p-values and PSI against the active reference; telemetry is pushed to the dashboard.",
      ],
      ["Guard the compute", "Cooldown must have expired and SET retraining_lock NX EX 600 must succeed."],
      ["Spawn the trainer", "docker-py launches a capped sibling container on driftguard_net."],
      [
        "Gate and promote",
        "Challenger beats champion on holdout F1 → atomic write, baseline refresh, POST /internal/reload.",
      ],
    ],
  },
  {
    key: "C",
    name: "Inspect & rollback",
    tone: "swap",
    steps: [
      [
        "Live event log",
        "Mission Control keeps an SSE connection to /events/stream and resumes from the last event id.",
      ],
      ["Pick a version", "The registry table shows every version with its trigger cause, scores and status."],
      [
        "Atomic swap back",
        "POST /internal/rollback validates the artifact, swaps the reference and flips the live pointer.",
      ],
    ],
  },
] as const;

function HowItWorks() {
  const reduce = useReducedMotion();
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (reduce || paused) return;
    const id = setInterval(() => setActive((a) => (a + 1) % PATHS.length), 7000);
    return () => clearInterval(id);
  }, [reduce, paused]);
  const path = PATHS[active];

  return (
    <section id="how" data-testid="how-it-works" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-20 sm:px-6">
      <Reveal className="mb-10 max-w-2xl">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">How it works</p>
        <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
          Trace a <em>request</em>
        </h2>
      </Reveal>
      <div
        className="grid gap-6 lg:grid-cols-[320px_1fr]"
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
      >
        <div className="flex gap-3 overflow-x-auto lg:flex-col" role="tablist">
          {PATHS.map((p, i) => (
            <button
              key={p.key}
              role="tab"
              aria-selected={i === active}
              onClick={() => setActive(i)}
              className={`panel min-w-[200px] flex-1 p-4 text-left transition lg:min-w-0 ${i === active ? "border-accent/60" : "opacity-70 hover:opacity-100"}`}
            >
              <span className="block font-mono text-xs" style={{ color: `rgb(var(--${p.tone}))` }}>
                Path {p.key}
              </span>
              <span className="mt-1 block font-semibold">{p.name}</span>
              <span className="mt-3 block h-1 overflow-hidden rounded-full bg-line">
                {i === active && !reduce && !paused && (
                  <motion.span
                    key={`bar-${active}`}
                    className="block h-full"
                    style={{ background: `rgb(var(--${p.tone}))` }}
                    initial={{ width: "0%" }}
                    animate={{ width: "100%" }}
                    transition={{ duration: 7, ease: "linear" }}
                  />
                )}
              </span>
            </button>
          ))}
        </div>
        <div className="panel min-h-[340px] p-6 sm:p-8">
          <AnimatePresence mode="wait">
            <motion.ol
              key={path.key}
              initial={reduce ? false : { opacity: 0, x: 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -16 }}
              transition={{ duration: 0.35 }}
              className="relative space-y-6"
            >
              <span className="absolute bottom-3 left-[15px] top-3 w-px bg-line" aria-hidden />
              {path.steps.map(([title, body], i) => (
                <li key={title} className="relative flex gap-4">
                  <span
                    className="relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-full border font-mono text-xs font-bold"
                    style={{
                      color: `rgb(var(--${path.tone}))`,
                      borderColor: `rgb(var(--${path.tone}) / 0.5)`,
                      background: "rgb(var(--surface))",
                    }}
                  >
                    {i + 1}
                  </span>
                  <div>
                    <h4 className="font-semibold">{title}</h4>
                    <p className="mt-1 text-sm leading-relaxed text-muted">{body}</p>
                  </div>
                </li>
              ))}
            </motion.ol>
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------ benchmarks */
type Stat = {
  value: number | null;
  decimals: number;
  prefix?: string;
  suffix?: string;
  label: string;
  sub: string;
};

function pct(v: number | null | undefined) {
  return v === null || v === undefined ? null : v * 100;
}

type N = number | null;
interface BenchData {
  hotswap: { failed_rate: N; rps: N; total_requests: N; p95_ms: N; p99_ms: N; served_v1: N; served_v2: N };
  mttr_s: N;
  recovery: { acc_pre: N; acc_drift: N; acc_post: N; f1_pre: N; f1_drift: N; f1_post: N };
  detection: { fpr: N; ks_ms: N; detect_rate_1sigma: N };
  noisy_neighbor: { idle_p95_ms: N; training_p95_ms: N };
}

function Benchmarks() {
  const b = bench as unknown as BenchData;
  const stats: Stat[] = [
    {
      value: pct(b.hotswap.failed_rate),
      decimals: 0,
      suffix: "%",
      label: "failed requests across a live hot-swap",
      sub: b.hotswap.rps
        ? `k6 · ${b.hotswap.rps} RPS · v1→v2 mid-test · ${b.hotswap.total_requests?.toLocaleString()} reqs`
        : "k6 load test",
    },
    {
      value: b.mttr_s,
      decimals: 1,
      suffix: " s",
      label: "MTTR: drift → fixed model live",
      sub: "detect · spawn · retrain · swap",
    },
    {
      value: pct(b.recovery.acc_post),
      decimals: 0,
      suffix: "%",
      label: "accuracy after auto-retrain",
      sub:
        b.recovery.acc_drift !== null
          ? `down to ${(b.recovery.acc_drift * 100).toFixed(0)}% under concept drift`
          : "under concept drift",
    },
    {
      value: b.detection.ks_ms,
      decimals: 1,
      suffix: " ms",
      label: "drift tests per window",
      sub: "6 features · 200 samples",
    },
    { value: pct(b.detection.fpr), decimals: 1, suffix: "%", label: "false-alarm rate", sub: "on clean traffic" },
    {
      value: b.hotswap.p95_ms,
      decimals: 1,
      suffix: " ms",
      label: "p95 latency under load",
      sub: "server round-trip, k6",
    },
  ];
  return (
    <section
      id="benchmarks"
      data-testid="benchmark-strip"
      className="relative scroll-mt-20 border-y border-line/60 bg-surface/40 py-20"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <Reveal className="mb-12 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">Benchmarks</p>
            <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
              Recovery and <em>request latency</em>
            </h2>
          </div>
          <p className="max-w-md text-sm text-muted">
            Reproducible with <code className="rounded bg-bg/70 px-1.5 py-0.5 font-mono text-xs">make k6</code> and{" "}
            <code className="rounded bg-bg/70 px-1.5 py-0.5 font-mono text-xs">make eval</code> on a laptop CPU.
          </p>
        </Reveal>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
          {stats.map((s, i) => (
            <Reveal key={s.label} delay={i * 0.06}>
              <div data-testid="benchmark-stat" className="panel h-full p-5 sm:p-6">
                <div className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">
                  <CountUp value={s.value} decimals={s.decimals} prefix={s.prefix} suffix={s.suffix} />
                </div>
                <div className="mt-2 text-sm font-medium">{s.label}</div>
                <div className="mt-1 font-mono text-[11px] text-muted">{s.sub}</div>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* --------------------------------------------------------------- marquee */
const TECH = [
  "FastAPI",
  "Redis",
  "SciPy",
  "Docker",
  "scikit-learn",
  "Prometheus",
  "React",
  "Python",
  "Vite",
  "Tailwind CSS",
  "Cloudflare",
  "GitHub Actions",
];
function Marquee() {
  return (
    <div className="stack relative overflow-hidden py-10 [mask-image:linear-gradient(90deg,transparent,black_12%,black_88%,transparent)]">
      <div className="flex w-max animate-marquee gap-3">
        {[...TECH, ...TECH].map((t, i) => (
          <span
            key={i}
            className="whitespace-nowrap rounded-full border border-line bg-surface/60 px-4 py-1.5 font-mono text-xs text-muted"
          >
            <i
              aria-hidden="true"
              style={{ maskImage: "url(/stack/" + t.toLowerCase().replace(/[- ]/g, "") + ".svg)" }}
            />
            {t}
          </span>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- footer */
function FinalCta() {
  return (
    <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6">
      <Reveal className="panel relative overflow-hidden p-10 text-center sm:p-14">
        <div className="pointer-events-none absolute -bottom-32 left-1/2 h-72 w-[700px] -translate-x-1/2 rounded-full bg-accent/20 blur-[100px]" />
        <Field />
        <h2 className="relative mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
          Run a <em>drift simulation</em>
        </h2>
        <p className="relative mx-auto mt-4 max-w-xl text-muted">
          Inject severe drift from the dashboard and follow every transition live, from KS breach to hot-swap.
        </p>
        <Link to="/app" data-testid="cta-launch" className="btn-primary relative mt-8 px-6 py-3 text-[15px]">
          Open Mission Control <ArrowRight size={17} />
        </Link>
      </Reveal>
      <footer className="mt-14 flex flex-col items-center justify-between gap-4 border-t border-line/60 pt-8 text-sm text-muted sm:flex-row">
        <Logo />
        <span className="font-mono text-xs">docker compose up · open :5173 · inject drift</span>
      </footer>
    </section>
  );
}

export default function Landing() {
  return (
    <div className="landing min-h-screen">
      <Nav />
      <main>
        <Hero />
        <Marquee />
        <Architecture />
        <Features />
        <HowItWorks />
        <Benchmarks />

        <FinalCta />
      </main>
    </div>
  );
}
