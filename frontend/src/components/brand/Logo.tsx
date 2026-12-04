/** The StockSense mark: a small orbit with a glowing body, in the theme's amber ramp. */
export function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <defs>
        <radialGradient id="logo-core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="var(--glow-1)" />
          <stop offset="60%" stopColor="var(--glow-3)" />
          <stop offset="100%" stopColor="var(--glow-4)" />
        </radialGradient>
      </defs>
      <ellipse cx="12" cy="12" rx="10" ry="4.6" transform="rotate(-24 12 12)" stroke="var(--glow-2)" strokeWidth="1.4" opacity="0.9" />
      <circle cx="12" cy="12" r="4.2" fill="url(#logo-core)" />
    </svg>
  );
}
