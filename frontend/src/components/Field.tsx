import { useRef, useEffect } from "react";
import gsap from "gsap";
import { useTheme } from "../lib/theme";

// Decorative field of particles. Only the pipeline phase controls the displacement.
export function Field({ breach = false }: { breach?: boolean }) {
  const el = useRef<HTMLCanvasElement>(null);
  const { theme } = useTheme();
  const motion = useRef({ offset: 0, phase: 0, x: 0.6 });
  useEffect(() => {
    const m = motion.current;
    const tween = gsap.to(m, {
      offset: breach ? 1 : 0,
      duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1.15,
      ease: "power3.inOut",
    });
    return () => {
      tween.kill();
    };
  }, [breach]);
  useEffect(() => {
    if (!window.CanvasRenderingContext2D) return;
    const canvas = el.current!,
      ctx = canvas.getContext("2d")!;
    const root = canvas.parentElement!,
      m = motion.current;
    let w = 0,
      h = 0,
      visible = true,
      last = 0;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const dark = theme === "dark";
    const draw = () => {
      if (!w || !h) return;
      ctx.clearRect(0, 0, w, h);
      const t = m.phase;
      ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
      const cols = Math.min(350, Math.ceil(w / 4)),
        rows = Math.min(88, Math.ceil(h / 2.7));
      const sin = Math.sin,
        cos = Math.cos;
      for (let j = 0; j < rows; j++) {
        const z = j / rows,
          angle = z * 5 + t;
        const hue = dark ? 188 + z * 55 : 205 + z * 43;
        ctx.fillStyle = "hsl(" + hue + " 95% " + (dark ? 65 : 45) + "%)";
        ctx.beginPath();
        for (let i = 0; i <= cols; i++) {
          const x = i / cols;
          const a = x * 11 + angle * 0.67;
          const peak = 0.5 + 0.5 * cos((x - 0.65) * 6.8 + z * 1.8);
          const ridge =
            0.24 * sin(a) +
            0.105 * sin(x * 23 - z * 4 + t) +
            0.13 * cos(x * 7 + angle * 1.3) +
            m.offset * 0.1 * sin(43 * x + angle);
          const v =
            0.51 +
            z * 0.43 +
            ridge * (0.38 + peak * 0.7) +
            0.09 * cos(9 * x - z * 2) -
            0.07 * Math.exp(-45 * (x - m.x) ** 2);
          const r = (0.5 + z * 0.72) * (1 + 0.18 * cos(a * 2));
          ctx.rect(x * w, v * h, r * 1.25, r * 1.25);
        }
        ctx.globalAlpha = 0.38 + 0.52 * sin(z * Math.PI);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };
    const resize = () => {
      const d = Math.min(2, devicePixelRatio);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = w * d;
      canvas.height = h * d;
      ctx.setTransform(d, 0, 0, d, 0, 0);
      draw();
    };
    const tick = (time: number) => {
      if (!visible || time - last < 0.04) return;
      last = time;
      m.phase = time * 0.32;
      draw();
    };
    const move = gsap.quickTo(m, "x", { duration: 1.3, ease: "power2.out" });
    const point = (e: PointerEvent) => move((e.clientX - canvas.getBoundingClientRect().x) / w);
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
    });
    io.observe(canvas);
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    resize();
    if (!reduced.matches) {
      gsap.ticker.add(tick);
      root.addEventListener("pointermove", point);
    }
    return () => {
      gsap.ticker.remove(tick);
      move.tween.kill();
      root.removeEventListener("pointermove", point);
      io.disconnect();
      ro.disconnect();
    };
  }, [theme, breach]);
  return <canvas className="field-art" ref={el} aria-hidden="true" />;
}
