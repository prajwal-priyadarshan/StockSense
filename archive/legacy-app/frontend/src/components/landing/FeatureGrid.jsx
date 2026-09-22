import React from 'react';
import { motion } from 'framer-motion';
import { Activity, Building2, MessagesSquare, Newspaper } from 'lucide-react';
import { Card, CardBody, CardDescription, CardTitle } from '../ui/Card';
import { ScoreBar, SectionHeading } from './primitives';
import { SAMPLE_BREAKDOWN } from './sampleAnalysis';

const breakdownByKey = Object.fromEntries(SAMPLE_BREAKDOWN.map((signal) => [signal.key, signal.value]));

// Each card's bar quotes the same sample score used in the hero and signal
// sections — the four numbers here are exactly the four that combine into
// the 0.62 shown earlier, so the page's "four signals" claim is demonstrated
// rather than just asserted.
const FEATURES = [
  {
    icon: Activity,
    title: 'Technical Context',
    description:
      'Momentum, trend, volatility, and price behavior are analyzed server-side and incorporated into the final signal.',
    signalKey: 'Technical',
  },
  {
    icon: Building2,
    title: 'Fundamental Strength',
    description:
      "Evaluate the company's underlying financial picture alongside market behavior instead of looking at price in isolation.",
    signalKey: 'Fundamentals',
  },
  {
    icon: Newspaper,
    title: 'News Intelligence',
    description:
      'Relevant news is collected, analyzed, and scored so headline tone becomes a measurable part of the signal.',
    signalKey: 'News',
  },
  {
    icon: MessagesSquare,
    title: 'Community Sentiment',
    description:
      'Public discussion and Reddit chatter are analyzed to capture retail sentiment that price history alone cannot show.',
    signalKey: 'Community',
  },
];

export function FeatureGrid() {
  return (
    <section id="product" className="scroll-mt-24 space-y-6">
      <SectionHeading
        eyebrow="What it does"
        title="Research that happens before you open the chart."
        description="StockSense AI brings the signals investors normally gather across multiple tabs into one explainable analysis."
      />

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {FEATURES.map((feature, index) => {
          const Icon = feature.icon;
          return (
            <motion.div
              key={feature.title}
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-60px' }}
              transition={{ duration: 0.4, delay: index * 0.08 }}
            >
              <Card className="h-full bg-overlay/[0.03] transition-all duration-200 hover:-translate-y-0.5 hover:bg-overlay/[0.07]">
                <CardBody>
                  <div className="w-fit rounded-2xl bg-brand-500/15 p-3 text-brand-fg">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-base">{feature.title}</CardTitle>
                  <CardDescription className="text-sm">{feature.description}</CardDescription>
                  <ScoreBar value={breakdownByKey[feature.signalKey]} className="pt-1" />
                </CardBody>
              </Card>
            </motion.div>
          );
        })}
      </div>
    </section>
  );
}
