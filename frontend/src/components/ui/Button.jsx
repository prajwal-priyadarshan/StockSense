import React from 'react';
import { cn } from '../../lib/utils';

const variants = {
  primary:
    'bg-brand-500 text-white shadow-glow hover:bg-brand-400 focus-visible:ring-brand-400',
  secondary:
    'border border-white/10 bg-white/5 text-text hover:bg-white/10 focus-visible:ring-white/30',
  ghost:
    'bg-transparent text-text hover:bg-white/10 focus-visible:ring-white/20',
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
        'inline-flex items-center justify-center gap-2 rounded-2xl font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:cursor-not-allowed disabled:opacity-50',
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    />
  );
}
