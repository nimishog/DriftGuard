import { AnimatePresence, motion } from "framer-motion";
import { ScrollText } from "lucide-react";
import { useEffect, useRef } from "react";
import type { PipelineEvent } from "../../lib/api";
import { clock, tagClasses } from "../../lib/format";

export function EventLog({ events }: { events: PipelineEvent[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [events]);

  return (
    <section data-testid="event-log-panel" className="panel flex h-full flex-col p-5">
      <div className="flex items-center justify-between">
        <h2 className="panel-title">
          <ScrollText size={14} /> Live Pipeline Events
        </h2>
        <span className="font-mono text-[11px] text-muted">{events.length} events</span>
      </div>
      <div
        ref={ref}
        data-testid="event-log"
        className="scroll-thin mt-3 h-[360px] flex-1 overflow-y-auto rounded-xl border border-line/70 bg-bg/60 p-3 font-mono text-[12px] leading-relaxed"
      >
        {events.length === 0 ? (
          <p className="text-muted">Waiting for pipeline events…</p>
        ) : (
          <AnimatePresence initial={false}>
            {events.map((e, i) => (
              <motion.div
                key={e.id ?? `${e.ts}-${i}`}
                data-testid="event-row"
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.25 }}
                className="flex gap-2 border-b border-line/20 py-1 last:border-0"
              >
                <time className="shrink-0 text-muted/70" dateTime={new Date(e.ts * 1000).toISOString()}>
                  {clock(e.ts)}
                </time>
                <span data-tag={e.tag} className={`w-[68px] shrink-0 font-semibold ${tagClasses[e.tag] ?? "text-muted"}`}>
                  [{e.tag}]
                </span>
                <span className="min-w-0 break-words text-ink/90">{e.message}</span>
              </motion.div>
            ))}
          </AnimatePresence>
        )}
      </div>
    </section>
  );
}
