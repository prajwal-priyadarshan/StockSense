import React from 'react';
import { motion } from 'framer-motion';
import { ArrowDown, ArrowRight } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { FieldLabel } from '../ui/Label';
import { ScoreBar, Section, SectionHeading } from './primitives';
import { SAMPLE_BREAKDOWN, SAMPLE_CONFIDENCE, SAMPLE_DECISION, SAMPLE_SCORE } from './sampleAnalysis';

export function SignalOverview() {
  return (
    <section id="signals" className="scroll-mt-24 space-y-6">
      <SectionHeading eyebrow="The core idea" title="Four signals. One score." />

      <Section className="overflow-hidden">
        <div className="grid items-center gap-6 lg:grid-cols-[1fr_auto_auto] lg:gap-8">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
            {SAMPLE_BREAKDOWN.map((signal, index) => (
              <motion.div
                key={signal.key}
                initial={{ opacity: 0, x: -10 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true, margin: '-60px' }}
                transition={{ duration: 0.4, delay: index * 0.08 }}
                className="rounded-2xl border border-border/10 bg-overlay/5 p-4"
              >
                <ScoreBar label={signal.key} value={signal.value} delay={0.2 + index * 0.08} />
              </motion.div>
            ))}
          </div>

          <div className="flex justify-center text-muted">
            <ArrowDown className="h-5 w-5 lg:hidden" aria-hidden="true" />
            <ArrowRight className="hidden h-5 w-5 lg:block" aria-hidden="true" />
          </div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-60px' }}
            transition={{ duration: 0.45, delay: 0.3 }}
            className="relative flex w-full flex-col items-center gap-3 rounded-3xl border border-brand-400/25 bg-overlay/[0.06] p-6 text-center shadow-glow lg:w-64"
          >
            <FieldLabel>StockSense score</FieldLabel>
            <p className="font-mono text-4xl font-medium tracking-tight tabular-nums text-brand-fg-strong">
              {SAMPLE_SCORE.toFixed(2)}
            </p>
            <Badge variant="success">
              {SAMPLE_DECISION}, {SAMPLE_CONFIDENCE.toLowerCase()}
            </Badge>
          </motion.div>
        </div>
      </Section>
    </section>
  );
}
