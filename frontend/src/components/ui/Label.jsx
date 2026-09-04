import React from 'react';
import { cn } from '../../lib/utils';

// Two small text idioms used everywhere a card or section needs a label
// above a value. Both replace the old `text-xs uppercase tracking-[0.24em]`
// treatment that was copy-pasted across ~10 files — the tracked-out caps
// read as generic template chrome. These read as data-sheet chrome instead:
// quiet, sentence case, set in the mono face reserved for numbers and
// declarative headlines elsewhere in the app.

// One per section — introduces a heading. The dot borrows the vocabulary of
// a live status light, which is honest here: every section is describing a
// live signal, not a static claim.
export function Eyebrow({ children, className }) {
  return (
    <p className={cn('inline-flex items-center gap-2 font-mono text-[13px] text-brand-fg', className)}>
      <span className="h-1.5 w-1.5 flex-shrink-0 rounded-full bg-brand-400" aria-hidden="true" />
      {children}
    </p>
  );
}

// Many per card — a field name in a data-dense row (Price, Sector, Signal
// breakdown). No dot: repeated dots across a grid of cards would be noise,
// not signal.
export function FieldLabel({ children, className, as: Tag = 'p' }) {
  return <Tag className={cn('font-mono text-[11px] tracking-tight text-muted', className)}>{children}</Tag>;
}
