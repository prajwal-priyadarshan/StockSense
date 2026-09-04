import React from 'react';
import { motion } from 'framer-motion';

// Deliberately capability facts rather than adoption numbers — the product is
// pre-traction, and invented user counts would be the first thing to ring
// false on a page whose whole pitch is "we show you the evidence".
const STATS = [
  { value: 'NSE + BSE', label: 'Indian equity coverage' },
  { value: '4', label: 'Signal layers' },
  { value: '3', label: 'Time horizons' },
  { value: 'Live', label: 'Research on demand' },
];

// A single bordered strip with internal dividers reads as one credibility
// summary rather than four separate cards competing for attention — it sits
// quietly under the hero instead of restarting the visual rhythm.
export function StatBand() {
  return (
    <div className="grid divide-y divide-border/10 rounded-3xl border border-border/10 bg-overlay/[0.03] sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">
      {STATS.map((stat, index) => (
        <motion.div
          key={stat.label}
          initial={{ opacity: 0, y: 8 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-60px' }}
          transition={{ duration: 0.35, delay: index * 0.06 }}
          className="flex items-baseline gap-2.5 px-5 py-4 sm:flex-col sm:items-start sm:gap-1"
        >
          <p className="font-mono text-xl font-medium tracking-tight text-brand-fg-strong sm:text-2xl">{stat.value}</p>
          <p className="text-xs leading-5 text-muted">{stat.label}</p>
        </motion.div>
      ))}
    </div>
  );
}
