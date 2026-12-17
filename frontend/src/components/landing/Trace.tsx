import { gsap } from "gsap";
import { useEffect, useRef } from "react";

// Each plot is a schematic, not measured telemetry.
const lines = [
  "M0 10H44C85 10 68 57 108 57H152 M0 57H44C85 57 68 10 108 10H152",
  "M0 56C45 56 31 8 60 8S75 56 152 56 M0 56C82 56 57 12 97 12S108 56 152 56",
  "M30 20L76 3L122 20L76 37Z M30 32L76 49L122 32 M30 44L76 61L122 44",
  "M0 53H33L65 17H94L115 8H152 M0 53H33L65 42H94L115 36H152",
  "M0 52H117C153 52 153 12 117 12H39M54 2L39 12L54 22",
  "M0 9H31V21H62V33H93V45H124V57H152",
];
export function Trace({ index }: { index: number }) {
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const plot = ref.current!;
    const card = plot.closest("article")!;
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const tween = gsap.fromTo(
        plot.querySelectorAll("path"),
        { strokeDashoffset: 1 },
        {
          strokeDashoffset: 0,
          duration: 0.85,
          ease: "power2.inOut",
          stagger: 0.045,
          paused: true,
          immediateRender: false,
        },
      );
      const play = () => tween.restart();
      card.addEventListener("pointerenter", play);
      return () => card.removeEventListener("pointerenter", play);
    });
    return () => mm.revert();
  }, []);
  return (
    <svg className="trace" ref={ref} viewBox="0 -4 152 80" aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <path
          key={i}
          d={lines[index]}
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
          opacity={1 - i * 0.15}
          transform={`translate(0 ${i * 2.6})`}
          pathLength={1}
          strokeDasharray="1 1"
        />
      ))}
    </svg>
  );
}
