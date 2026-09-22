import React from 'react';
import { Link } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import { cn } from '../../lib/utils';
import { Eyebrow } from '../ui/Label';

// The landing page needs button-shaped links in half a dozen places. <Button>
// renders a real <button>, so these mirror its primary/secondary variants for
// react-router <Link> instead of repeating the class string in every section.
const ctaVariants = {
  primary:
    'bg-brand-500 text-white shadow-glow hover:bg-brand-400 hover:shadow-[0_0_0_1px_rgba(107,124,152,0.35),0_18px_42px_rgba(107,124,152,0.35)] focus-visible:ring-brand-400',
  secondary:
    'border border-border/10 bg-overlay/5 text-text hover:border-brand-300/40 hover:bg-overlay/15 focus-visible:ring-brand-300/40',
};

const ctaSizes = {
  sm: 'h-10 px-3.5 text-xs',
  md: 'h-11 px-4 text-sm',
  lg: 'h-12 px-5 text-sm sm:text-base',
};

export function CtaLink({ variant = 'primary', size = 'lg', className, ...props }) {
  return (
    <Link
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-2xl font-medium transition-all duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-bg',
        ctaVariants[variant],
        ctaSizes[size],
        className,
      )}
      {...props}
    />
  );
}

// Full-width band used for the hero, pricing, and closing call to action. The
// AppShell already applies the page gutter, so sections only own their own
// padding and surface treatment.
export function Section({ className, ...props }) {
  return (
    <section
      className={cn('rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-8', className)}
      {...props}
    />
  );
}

export function SectionHeading({ eyebrow, title, description, centered = false, className }) {
  return (
    <div className={cn('max-w-2xl', centered && 'mx-auto text-center', className)}>
      {eyebrow && <Eyebrow className={cn(centered && 'justify-center')}>{eyebrow}</Eyebrow>}
      <h2 className="mt-3 font-mono text-2xl font-medium tracking-tight text-balance sm:text-3xl">{title}</h2>
      {description && <p className="mt-3 text-sm leading-6 text-text/72 sm:text-base">{description}</p>}
    </div>
  );
}

const barTones = {
  brand: 'bg-brand-500',
  emerald: 'bg-emerald-500',
};

// A labelled, animated fill bar for a 0–1 score. Reused by the hero preview,
// the signal-overview convergence, and the horizons section so the "score as
// a bar" visual language reads as one consistent system everywhere it shows
// up, not three different implementations.
export function ScoreBar({ label, value, tone = 'brand', delay = 0, className }) {
  const prefersReducedMotion = useReducedMotion();
  const pct = Math.max(0, Math.min(1, value)) * 100;

  return (
    <div className={cn('flex items-center gap-3', className)}>
      {label && <span className="w-16 flex-shrink-0 font-mono text-xs text-muted">{label}</span>}
      <div
        className="h-2 flex-1 overflow-hidden rounded-full bg-overlay/10"
        role="img"
        aria-label={`${label ? `${label}: ` : ''}${value.toFixed(2)} out of 1.00`}
      >
        <motion.div
          className={cn('h-full rounded-full', barTones[tone])}
          initial={{ width: prefersReducedMotion ? `${pct}%` : 0 }}
          whileInView={{ width: `${pct}%` }}
          viewport={{ once: true }}
          transition={{ duration: 0.7, delay, ease: 'easeOut' }}
        />
      </div>
      <span className="w-10 flex-shrink-0 text-right font-mono text-xs tabular-nums text-text/80">{value.toFixed(2)}</span>
    </div>
  );
}
