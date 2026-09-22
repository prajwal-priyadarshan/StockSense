import React from 'react';
import { motion } from 'framer-motion';
import { Section, SectionHeading } from './primitives';

const STEPS = [
  {
    number: '01',
    title: 'Sign in',
    description: 'Create your account using email/password or Google.',
  },
  {
    number: '02',
    title: 'Pick a stock',
    description: 'Search the NSE and BSE universe or choose from ranked stocks.',
  },
  {
    number: '03',
    title: 'Run analysis',
    description: 'StockSense analyzes price action, fundamentals, news, and community sentiment.',
  },
  {
    number: '04',
    title: 'Understand the signal',
    description: 'Review the score, confidence, reasoning, and supporting sources.',
  },
];

export function HowItWorks() {
  return (
    <Section id="how-it-works" className="scroll-mt-24">
      <SectionHeading
        eyebrow="How it works"
        title="Four steps from ticker to decision."
        description="The flow is deliberately short. Most of the work happens after you press the button, not before."
      />

      {/* Horizontal on desktop; a vertical timeline (connecting rail down the
          left edge) on mobile, since four side-by-side cards would either
          overflow or shrink illegibly on a narrow screen. */}
      <div className="relative mt-8 grid gap-6 md:grid-cols-4 md:gap-4">
        <div className="absolute left-[18px] top-2 bottom-2 w-px bg-border/10 md:hidden" aria-hidden="true" />

        {STEPS.map((step, index) => (
          <motion.div
            key={step.number}
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-60px' }}
            transition={{ duration: 0.4, delay: index * 0.08 }}
            className="relative flex gap-4 pl-0 md:flex-col md:gap-0"
          >
            <div className="relative z-10 flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-2xl border border-border/10 bg-bg text-sm font-semibold text-brand-fg">
              {step.number}
            </div>
            <div className="pt-1 md:pt-4">
              <p className="text-sm font-medium text-text">{step.title}</p>
              <p className="mt-1.5 text-xs leading-5 text-muted">{step.description}</p>
            </div>
          </motion.div>
        ))}
      </div>
    </Section>
  );
}
