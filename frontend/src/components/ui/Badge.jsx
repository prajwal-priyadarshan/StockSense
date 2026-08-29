import React from 'react';
import { cn } from '../../lib/utils';

const variants = {
  default: 'bg-overlay/10 text-text border-border/10',
  success: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/20',
  warning: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/20',
  danger: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/20',
  brand: 'bg-brand-500/15 text-brand-fg border-brand-400/20',
};

export function Badge({ className, variant = 'default', ...props }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium tracking-wide',
        variants[variant],
        className,
      )}
      {...props}
    />
  );
}
