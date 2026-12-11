import { motion, useReducedMotion, type HTMLMotionProps } from "framer-motion";

/** Fade/slide-in on scroll; renders fully visible (no animation) under prefers-reduced-motion. */
export function Reveal({ delay = 0, y = 24, ...rest }: HTMLMotionProps<"div"> & { delay?: number; y?: number }) {
  const reduce = useReducedMotion();
  if (reduce) return <motion.div {...rest} />;
  return (
    <motion.div
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}
      {...rest}
    />
  );
}
