import React from 'react';
import { ChartCandlestick } from 'lucide-react';
import { cn } from '../../lib/utils';

// The one StockSense AI logo mark — a candlestick glyph in a brand-tinted
// rounded square plus the "StockSense AI" wordmark. Originally defined only
// in the landing Navbar; every other brand mark in the app (the AppShell
// header, the mobile sidebar) drifted onto its own icon/text over time. This
// is now the single source of truth so the logo is identical everywhere —
// import this instead of hand-rolling the icon+wordmark markup again.
const SIZES = {
  sm: { box: 'h-9 w-9 rounded-xl', icon: 'h-4 w-4', text: 'text-[15px]' },
  md: { box: 'h-10 w-10 rounded-2xl', icon: 'h-5 w-5', text: 'text-[15px]' },
};

export function Brand({ size = 'sm', tagline, className }) {
  const s = SIZES[size] ?? SIZES.sm;
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <span className={cn('flex flex-shrink-0 items-center justify-center bg-brand-500/15 text-brand-fg', s.box)}>
        <ChartCandlestick className={s.icon} aria-hidden="true" />
      </span>
      <div>
        <span className={cn('font-semibold leading-none tracking-tight text-text', s.text)}>
          StockSense<span className="ml-1 font-medium text-brand-fg">AI</span>
        </span>
        {tagline && <p className="mt-0.5 text-sm text-text/80">{tagline}</p>}
      </div>
    </div>
  );
}
