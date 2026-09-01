import React from 'react';
import { motion } from 'framer-motion';
import { Check } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { cn } from '../../lib/utils';
import { CtaLink, SectionHeading } from './primitives';

// PLACEHOLDER PRICING — no billing is wired up yet, so these tiers describe the
// intended packaging rather than live plans. Every CTA below routes to the
// project's existing /signup or /signin — there is no separate checkout or
// payment flow to wire up, and none is invented here.
const PLANS = [
  {
    name: 'Starter',
    price: '₹0',
    cadence: 'forever',
    description: 'Enough to judge whether the signal is worth your time.',
    features: ['Cached analysis on tracked tickers', '3 live analyses per day', '1D / 1W / 1M scores'],
    cta: 'Start Free',
    to: '/signup',
  },
  {
    name: 'Pro',
    price: '₹499',
    cadence: 'per month',
    description: 'For the investor running real research every session.',
    features: [
      'Unlimited live analyses',
      'Full NSE and BSE universe',
      'News and Reddit source drill-down',
      'Price history and fundamentals',
      'Email support',
    ],
    cta: 'Upgrade to Pro',
    to: '/signup',
    featured: true,
  },
  {
    name: 'Desk',
    price: '₹1,999',
    cadence: 'per month',
    description: 'For a small team sharing one research workflow.',
    features: ['Everything in Pro', '5 seats', 'Scheduled pipelines', 'API access', 'Onboarding and support'],
    cta: 'Talk to us',
    to: '/signup',
  },
];

export function Pricing() {
  return (
    <section id="pricing" className="scroll-mt-24 space-y-8">
      <SectionHeading
        centered
        eyebrow="Pricing"
        title="Start free. Upgrade when the signal earns it."
        description="Every plan returns the same explainable score — the paid tiers lift the limits and open the source data behind it."
      />

      <div className="grid gap-4 lg:grid-cols-3 lg:items-start">
        {PLANS.map((plan, index) => (
          <motion.div
            key={plan.name}
            initial={{ opacity: 0, y: 14 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-60px' }}
            transition={{ duration: 0.4, delay: index * 0.08 }}
            className={cn(
              'flex h-full flex-col rounded-3xl border p-6',
              plan.featured
                ? 'border-brand-400/30 bg-overlay/[0.08] shadow-glow lg:-mt-3 lg:pb-8 lg:pt-8'
                : 'border-border/10 bg-overlay/[0.03]',
            )}
          >
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-medium text-text">{plan.name}</p>
              {plan.featured && <Badge variant="brand">Most popular</Badge>}
            </div>

            <div className="mt-4 flex items-baseline gap-1.5">
              <span className="text-3xl font-semibold tracking-tight tabular-nums">{plan.price}</span>
              <span className="text-xs text-muted">{plan.cadence}</span>
            </div>

            <p className="mt-3 text-xs leading-5 text-muted">{plan.description}</p>

            <ul className="mt-6 space-y-3">
              {plan.features.map((feature) => (
                <li key={feature} className="flex items-start gap-2.5 text-sm leading-6 text-text/85">
                  <Check className="mt-1 h-3.5 w-3.5 flex-shrink-0 text-brand-fg" aria-hidden="true" />
                  {feature}
                </li>
              ))}
            </ul>

            <CtaLink
              to={plan.to}
              variant={plan.featured ? 'primary' : 'secondary'}
              size="md"
              className="mt-8 w-full"
            >
              {plan.cta}
            </CtaLink>
          </motion.div>
        ))}
      </div>

      <p className="text-center text-xs text-muted">
        Prices in INR. StockSense AI is a research tool, not a broker — no plan places trades on your behalf.
      </p>
    </section>
  );
}
