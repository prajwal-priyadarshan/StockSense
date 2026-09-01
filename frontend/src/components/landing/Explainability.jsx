import React from 'react';
import { motion } from 'framer-motion';
import { CheckCircle2 } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Section } from './primitives';
import { SAMPLE_CONFIDENCE, SAMPLE_DECISION, SAMPLE_REASONS } from './sampleAnalysis';

export function Explainability() {
  return (
    <Section>
      <div className="grid gap-8 lg:grid-cols-[1fr_1fr] lg:items-center">
        <div className="max-w-md space-y-4">
          <p className="text-xs uppercase tracking-[0.24em] text-muted">Explainable by design</p>
          <h2 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
            Don&apos;t just get a signal.
            <br />
            Understand why.
          </h2>
          <p className="text-sm leading-6 text-text/72 sm:text-base">
            StockSense AI gives you the signal and the reasoning behind it, so you never have to take a call on
            faith.
          </p>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-60px' }}
          transition={{ duration: 0.4 }}
          className="rounded-2xl border border-border/10 bg-overlay/5 p-5 sm:p-6"
        >
          <Badge variant="success">
            {SAMPLE_DECISION} · {SAMPLE_CONFIDENCE}
          </Badge>
          <p className="mt-4 text-xs uppercase tracking-[0.24em] text-muted">Why?</p>
          <ul className="mt-3 space-y-2.5">
            {SAMPLE_REASONS.map((reason) => (
              <li key={reason} className="flex items-start gap-2.5 text-sm leading-6 text-text/90">
                <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-500 dark:text-emerald-400" aria-hidden="true" />
                {reason}
              </li>
            ))}
          </ul>
        </motion.div>
      </div>
    </Section>
  );
}
