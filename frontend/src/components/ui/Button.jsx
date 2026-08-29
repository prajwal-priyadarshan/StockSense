import React from 'react';
import { cn } from '../../lib/utils';

const variants = {
  primary:
    'bg-brand-500 text-white shadow-glow hover:bg-brand-400 hover:shadow-[0_0_0_1px_rgba(107,124,152,0.35),0_18px_42px_rgba(107,124,152,0.35)] focus-visible:ring-brand-400 active:scale-[0.98]',
  secondary:
    'border border-border/10 bg-overlay/5 text-text hover:border-brand-300/40 hover:bg-overlay/15 hover:text-text focus-visible:ring-brand-300/40 active:scale-[0.98]',
  ghost:
    'bg-transparent text-text hover:bg-overlay/10 hover:text-brand-fg focus-visible:ring-brand-300/30 active:scale-[0.98]',
};

const sizes = {
  sm: 'h-9 px-3 text-sm',
  md: 'h-11 px-4 text-sm',
  lg: 'h-12 px-5 text-base',
};

export function Button({ className, variant = 'primary', size = 'md', ...props }) {
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-2xl font-medium transition-all duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:translate-y-0',
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    />
  );
}
