import React from 'react';
import { cn } from '../../lib/utils';

export function Input({ className, ...props }) {
  return (
    <input
      className={cn(
        'h-12 w-full rounded-2xl border border-white/10 bg-white/5 px-4 text-sm text-text placeholder:text-muted outline-none transition focus:border-brand-400 focus:bg-white/10 focus:ring-2 focus:ring-brand-500/20',
        className,
      )}
      {...props}
    />
  );
}
