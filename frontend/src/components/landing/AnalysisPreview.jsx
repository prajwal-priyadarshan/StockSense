import React from 'react';
import { AnalysisCard } from './AnalysisCard';
import { SectionHeading } from './primitives';

export function AnalysisPreview() {
  return (
    <section className="space-y-6">
      <SectionHeading centered eyebrow="Proof, not a promise" title="See what an analysis actually looks like." />
      <AnalysisCard size="large" className="mx-auto max-w-3xl" />
    </section>
  );
}
