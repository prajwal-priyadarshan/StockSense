import React from 'react';
import { Hero } from '../components/landing/Hero';
import { StatBand } from '../components/landing/StatBand';
import { FeatureGrid } from '../components/landing/FeatureGrid';
import { SignalOverview } from '../components/landing/SignalOverview';
import { Explainability } from '../components/landing/Explainability';
import { Horizons } from '../components/landing/Horizons';
import { HowItWorks } from '../components/landing/HowItWorks';
import { AnalysisPreview } from '../components/landing/AnalysisPreview';
import { Pricing } from '../components/landing/Pricing';
import { Faq } from '../components/landing/Faq';
import { FinalCta } from '../components/landing/FinalCta';
import { Footer } from '../components/landing/Footer';

// Public landing page at "/". Each section lives in components/landing so the
// marketing copy stays editable without wading through a single long file.
// The order tells one story: what it is → why it matters → how it works →
// why to trust it → what the output looks like → what it costs → convert.
// It never names or links to the authenticated app's own pages (Dashboard,
// Prediction, stock detail) — the only actions are Sign in / Get Started,
// both wired to the project's existing auth routes.
export default function Home() {
  return (
    <div className="space-y-14 sm:space-y-16 lg:space-y-20">
      <Hero />
      <StatBand />
      <FeatureGrid />
      <SignalOverview />
      <Explainability />
      <Horizons />
      <HowItWorks />
      <AnalysisPreview />
      <Pricing />
      <Faq />
      <FinalCta />
      <Footer />
    </div>
  );
}
