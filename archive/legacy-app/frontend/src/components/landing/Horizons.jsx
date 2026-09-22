import React from 'react';
import { motion } from 'framer-motion';
import { SectionHeading, ScoreBar } from './primitives';
import { SAMPLE_HORIZONS, SAMPLE_HORIZON_QUESTIONS } from './sampleAnalysis';

export function Horizons() {
  return (
    <section className="space-y-6">
      <SectionHeading
        eyebrow="Not one generic call"
        title="One stock. Three time horizons."
        description="Short-term noise and medium-term thesis rarely move together. StockSense AI scores them separately instead of collapsing everything into a single prediction."
      />

      <div className="grid gap-4 md:grid-cols-3">
        {SAMPLE_HORIZONS.map((horizon, index) => (
          <motion.div
            key={horizon.key}
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-60px' }}
            transition={{ duration: 0.4, delay: index * 0.1 }}
            className="rounded-2xl border border-border/10 bg-overlay/5 p-5"
          >
            <p className="text-sm font-semibold tracking-tight text-text">{horizon.key}</p>
            <p className="mt-1.5 text-xs leading-5 text-muted">{SAMPLE_HORIZON_QUESTIONS[horizon.key]}</p>
            <ScoreBar value={horizon.value} className="mt-5" />
          </motion.div>
        ))}
      </div>
    </section>
  );
}
