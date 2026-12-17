import { useId, useRef, useState, useLayoutEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

type Align = "left" | "center" | "right";

// Position outside scrollable chart and table containers. Keep help reachable by keyboard.
export function Tip({
  text,
  children,
  align = "left",
}: {
  text: string;
  children: ReactNode;
  align?: Align;
  icon?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const target = useRef<HTMLSpanElement>(null);
  const popup = useRef<HTMLSpanElement>(null);
  const id = useId();
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      if (!target.current || !popup.current) return;
      const box = target.current.getBoundingClientRect();
      const tip = popup.current;
      const left = box.left + (box.width - tip.offsetWidth) * (align === "left" ? 0 : align === "right" ? 1 : 0.5);
      tip.style.left = Math.max(10, Math.min(left, innerWidth - tip.offsetWidth - 10)) + "px";
      tip.style.top =
        (box.bottom + tip.offsetHeight + 80 > innerHeight
          ? Math.max(8, box.top - tip.offsetHeight - 9)
          : box.bottom + 9) + "px";
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open, align, text]);
  return (
    <span
      ref={target}
      className="relative inline-flex cursor-help items-center gap-1 outline-none"
      tabIndex={0}
      aria-describedby={open ? id : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
    >
      {children}
      {open &&
        createPortal(
          <span
            ref={popup}
            role="tooltip"
            id={id}
            className="fixed pointer-events-none z-[100] w-64 max-w-[90vw] rounded-lg border border-line bg-surface px-3 py-2 shadow-xl"
          >
            {text}
          </span>,
          document.body,
        )}
    </span>
  );
}
