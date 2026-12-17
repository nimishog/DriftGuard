import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, ScrollText } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { PipelineEvent } from "../../lib/api";
import { clock, tagClasses } from "../../lib/format";
import { Tip } from "../ui/Tooltip";

/** Rows shown while collapsed; the dropdown reveals the full (capped) history. */
export const COMPACT_ROWS = 8;

const LOG_TIP =
  "Every pipeline transition, streamed live over Server-Sent Events. [STREAM] traffic & windows · [DRIFT] drift tests and retrain decisions · [DOCKER] trainer containers · [GATE] champion-vs-challenger verdicts · [SERVE] model swaps and rollbacks.";

export function EventLog({ events }: { events: PipelineEvent[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [expanded, setExpanded] = useState(false);
  const collapsible = events.length > COMPACT_ROWS;
  // newest first: the latest transition is always at the top of the list
  const shown = (collapsible && !expanded ? events.slice(-COMPACT_ROWS) : events).slice().reverse();

  useEffect(() => {
    const el = ref.current;
    if (el) el.scrollTop = 0; // keep the newest event (top row) in view
  }, [events, expanded]);

  return (
    <section data-testid="event-log-panel" className="panel flex h-full flex-col p-5">
      <div className="flex items-center justify-between">
        <h2 className="panel-title">
          <ScrollText size={14} />
          <Tip text={LOG_TIP}>Pipeline events</Tip>
        </h2>
        <span className="font-mono text-[11px] text-muted">
          {collapsible && !expanded
            ? `latest ${COMPACT_ROWS} of ${events.length}`
            : `${events.length} ${events.length === 1 ? "event" : "events"}`}
        </span>
      </div>
      <div
        ref={ref}
        data-testid="event-log"
        className={`scroll-thin mt-3 overflow-y-auto rounded-xl border border-line/70 bg-bg/60 p-3 font-mono text-[12px] leading-relaxed transition-[max-height] duration-300 ${
          expanded ? "max-h-[560px]" : "max-h-[380px]"
        }`}
      >
        {events.length === 0 ? (
          <p className="text-muted">Waiting for pipeline events…</p>
        ) : (
          <AnimatePresence initial={false}>
            {shown.map((e, i) => (
              <motion.div
                key={e.id ?? `${e.ts}-${i}`}
                data-testid="event-row"
                layout="position"
                initial={{ opacity: 0, y: -10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25 }}
                className="flex gap-2 border-b border-line/20 py-1 last:border-0"
              >
                <time className="shrink-0 text-muted/70" dateTime={new Date(e.ts * 1000).toISOString()}>
                  {clock(e.ts)}
                </time>
                <span
                  data-tag={e.tag}
                  className={`w-[68px] shrink-0 font-semibold ${tagClasses[e.tag] ?? "text-muted"}`}
                >
                  [{e.tag}]
                </span>
                <span className="min-w-0 break-words text-ink/90">{e.message}</span>
              </motion.div>
            ))}
          </AnimatePresence>
        )}
      </div>
      {collapsible && (
        <button
          type="button"
          data-testid="event-log-toggle"
          aria-expanded={expanded}
          onClick={() => setExpanded((x) => !x)}
          className="mt-3 inline-flex items-center justify-center gap-1.5 self-center rounded-lg border border-line bg-surface/60 px-3 py-1.5 text-xs font-medium text-muted transition hover:border-accent/60 hover:text-ink"
        >
          {expanded
            ? `Show latest ${COMPACT_ROWS}`
            : `Show all ${events.length} ${events.length === 1 ? "event" : "events"}`}
          <ChevronDown size={14} className={`transition-transform ${expanded ? "rotate-180" : ""}`} />
        </button>
      )}
    </section>
  );
}
