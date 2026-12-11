export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="dg-logo" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="rgb(var(--accent))" />
          <stop offset="1" stopColor="rgb(var(--accent-2))" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="9" fill="rgb(var(--surface-2))" stroke="url(#dg-logo)" strokeWidth="1.5" />
      <path d="M6 20c3-9 6-9 9 0s6 9 11-4" fill="none" stroke="url(#dg-logo)" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="26" cy="16" r="2.4" fill="rgb(var(--healthy))" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className="text-[17px] font-bold tracking-tight">
        Drift<span className="text-accent">Guard</span>
      </span>
    </span>
  );
}
