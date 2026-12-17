export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path fill="currentColor" d="M2 4H17L13 10H2ZM2 13H11L7 19H2Z" />
      <path fill="var(--signal)" d="M20 4A12 12 0 0 1 20 28H2L6 22H20A6 6 0 0 0 20 10H16Z" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className="text-[22px] font-bold tracking-[-.06em]">DriftGuard</span>
    </span>
  );
}
