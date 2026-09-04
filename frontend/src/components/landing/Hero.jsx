import React from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowRight } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { AnalysisCard } from './AnalysisCard';
import { CtaLink } from './primitives';

export function Hero() {
  return (
    <section className="pt-2 sm:pt-4">
      <div className="grid gap-10 lg:grid-cols-[1.05fr_0.95fr] lg:items-center">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="space-y-6"
        >
          <Badge variant="brand" className="w-fit">
            AI-powered research for NSE &amp; BSE
          </Badge>

          <h1 className="max-w-xl font-mono text-4xl font-medium leading-[1.1] tracking-tight text-balance sm:text-5xl lg:text-[3.1rem]">
            Every signal on a stock.
            <br />
            One explainable view.
          </h1>

          <p className="max-w-lg text-base leading-7 text-text/72">
            StockSense AI combines price action, fundamentals, news, and community sentiment into one explainable
            signal for your next day, week, and month.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <CtaLink to="/signup" size="lg">
              Get Started — It&apos;s Free
              <ArrowRight className="h-4 w-4" />
            </CtaLink>
            <a
              href="#how-it-works"
              className="inline-flex h-12 items-center justify-center gap-1.5 rounded-2xl px-4 text-sm font-medium text-text/80 transition-colors duration-200 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
            >
              See how it works
              <span aria-hidden="true">↓</span>
            </a>
          </div>

          <div className="space-y-1">
            <p className="text-xs text-muted">No credit card required. Start with 3 live analyses a day.</p>
            <p className="text-xs text-muted">
              Already have an account?{' '}
              <Link
                to="/signin"
                className="font-medium text-brand-fg underline-offset-4 hover:text-brand-fg-strong hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40 rounded"
              >
                Sign in
              </Link>
            </p>
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.1 }}
        >
          <AnalysisCard />
        </motion.div>
      </div>
    </section>
  );
}
