import { animate, useInView, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export function CountUp({ value, decimals = 0, prefix = "", suffix = "" }: { value: number | null; decimals?: number; prefix?: string; suffix?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const [shown, setShown] = useState<number | null>(reduce ? value : 0);
  useEffect(() => {
    if (value === null) return;
    if (reduce || !inView) {
      if (reduce) setShown(value);
      return;
    }
    const c = animate(0, value, { duration: 1.4, ease: [0.22, 1, 0.36, 1], onUpdate: setShown });
    return () => c.stop();
  }, [value, inView, reduce]);
  return (
    <span ref={ref} className="tabular-nums">
      {value === null || shown === null ? "—" : `${prefix}${shown.toFixed(decimals)}${suffix}`}
    </span>
  );
}
