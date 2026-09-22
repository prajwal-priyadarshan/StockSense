import React from 'react';
import { ArrowRight } from 'lucide-react';
import { CtaLink, Section } from './primitives';

export function FinalCta() {
  return (
    <Section className="bg-overlay/[0.06] text-center">
      <div className="mx-auto max-w-2xl space-y-6">
        <h2 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
          Stop switching between tabs.
          <br />
          Start with one signal.
        </h2>
        <p className="text-sm leading-6 text-text/72 sm:text-base">
          StockSense AI brings market data, fundamentals, news, and community sentiment into one explainable view.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <CtaLink to="/signup">
            Get Started Free
            <ArrowRight className="h-4 w-4" />
          </CtaLink>
          <CtaLink to="/signin" variant="secondary">
            Sign In
          </CtaLink>
        </div>
      </div>
    </Section>
  );
}
