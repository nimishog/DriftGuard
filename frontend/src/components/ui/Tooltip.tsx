import { Info } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

type Align = "left" | "center" | "right";
const alignClass: Record<Align, string> = {
  left: "left-0",
  center: "left-1/2 -translate-x-1/2",
  right: "right-0",
};

/** Hover / keyboard-focus explanation. Renders the trigger plus a small ⓘ icon. */
export function Tip({ text, children, align = "left", icon = true }: { text: string; children: ReactNode; align?: Align; icon?: boolean }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span
      className="relative inline-flex cursor-help items-center gap-1 outline-none"
      tabIndex={0}
      aria-describedby={open ? id : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {children}
      {icon && <Info size={11} className="shrink-0 opacity-60" aria-hidden />}
      {open && (
        <span
          id={id}
          role="tooltip"
          className={`absolute top-full z-50 mt-2 w-64 rounded-xl border border-line bg-surface px-3 py-2 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-ink shadow-xl ${alignClass[align]}`}
        >
          {text}
        </span>
      )}
    </span>
  );
}
