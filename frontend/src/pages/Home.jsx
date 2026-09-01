import React from 'react';
import {
  ArrowRight,
  BarChart3,
  BrainCircuit,
  Lock,
  Layers3,
  LineChart,
  LogIn,
  Newspaper,
  ShieldCheck,
  Sparkles,
  Workflow,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Badge } from '../components/ui/Badge';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { useAuth } from '../context/AuthContext';

const highlights = [
  { title: 'Live signal pipeline', description: 'Blend price, fundamentals, news, and Reddit sentiment into one polished output.', icon: Workflow },
  { title: 'Decision ready UI', description: 'Fast, legible cards and score summaries that feel like a modern SaaS dashboard.', icon: BrainCircuit },
  { title: 'Built for demos', description: 'Responsive layout, realistic empty states, and premium motion for presentations.', icon: ShieldCheck },
];

const workflow = [
  'Sign in with your email or continue with Google.',
  'Pick a ticker or search the universe.',
  'Review the AI signal, sentiment, and price context.',
  'Share the result with a clean, production-ready presentation.',
];

// The three surfaces that open after sign-in. Shown here (locked) so a visitor
// knows exactly what an account unlocks before being asked for one.
const gatedFeatures = [
  {
    title: 'Market dashboard',
    description: 'The tracked universe with market caps, movers, and AI-ranked top picks.',
    icon: BarChart3,
    to: '/dashboard',
    cta: 'Open dashboard',
  },
  {
    title: 'Live prediction',
    description: 'Run the full pipeline on any NSE or BSE ticker and get 1D / 1W / 1M scores.',
    icon: LineChart,
    to: '/predict',
    cta: 'Run a prediction',
  },
  {
    title: 'Stock deep dive',
    description: 'Per-symbol price history, fundamentals, and the news behind the sentiment.',
    icon: Newspaper,
    to: '/stock/TCS.NS',
    cta: 'See an example',
  },
];

export default function Home() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-8">
        <div className="grid gap-8 lg:grid-cols-[1.15fr_0.85fr] lg:items-start">
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="space-y-5">
            <Badge variant="brand" className="w-fit">
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              Premium stock intelligence
            </Badge>
            <div className="space-y-4">
              <h2 className="max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
                An investor-demo ready platform for stock nowcasting and decision support.
              </h2>
              <p className="max-w-2xl text-sm leading-6 text-text/72 sm:text-base">
                StockSense AI combines pricing, sentiment, and signal scoring into a polished experience for Indian markets. The interface is designed to feel like a modern SaaS product: clear, confident, and easy to present.
              </p>
            </div>

            {user ? (
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/predict"
                  className="inline-flex h-12 items-center gap-2 rounded-2xl bg-brand-500 px-5 text-sm font-medium text-white shadow-glow transition-all duration-200 hover:bg-brand-400"
                >
                  Try prediction
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/dashboard"
                  className="inline-flex h-12 items-center gap-2 rounded-2xl border border-border/10 bg-overlay/5 px-5 text-sm font-medium text-text transition-all duration-200 hover:bg-overlay/10"
                >
                  View dashboard
                </Link>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-3">
                  <Link
                    to="/signin"
                    className="inline-flex h-12 items-center gap-2 rounded-2xl bg-brand-500 px-5 text-sm font-medium text-white shadow-glow transition-all duration-200 hover:bg-brand-400"
                  >
                    <LogIn className="h-4 w-4" />
                    Sign in to continue
                  </Link>
                  <Link
                    to="/signup"
                    className="inline-flex h-12 items-center gap-2 rounded-2xl border border-border/10 bg-overlay/5 px-5 text-sm font-medium text-text transition-all duration-200 hover:bg-overlay/10"
                  >
                    Create an account
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
                <p className="flex items-center gap-1.5 text-xs text-muted">
                  <Lock className="h-3.5 w-3.5" />
                  The dashboard, predictions, and stock pages open once you sign in.
                </p>
              </div>
            )}
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, delay: 0.05 }} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
            <Card className="bg-overlay/[0.03]">
              <CardHeader>
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-muted">Why it matters</p>
                  <CardTitle className="mt-2 text-base sm:text-lg">One interface, three layers of intelligence</CardTitle>
                </div>
              </CardHeader>
              <CardBody>
                <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1">
                  {[
                    { label: 'Market data', value: 'Prices, fundamentals, sectors' },
                    { label: 'Sentiment', value: 'News and Reddit cues' },
                    { label: 'AI score', value: 'Actionable 1d / 1w / 1m view' },
                  ].map((item) => (
                    <div key={item.label} className="rounded-2xl border border-border/10 bg-overlay/5 p-4">
                      <p className="text-xs uppercase tracking-[0.24em] text-muted">{item.label}</p>
                      <p className="mt-2 text-sm leading-6 text-text/90">{item.value}</p>
                    </div>
                  ))}
                </div>
              </CardBody>
            </Card>
          </motion.div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {highlights.map((item, index) => {
          const Icon = item.icon;
          return (
            <motion.div key={item.title} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, delay: index * 0.08 }}>
              <Card className="h-full bg-overlay/[0.03]">
                <CardHeader>
                  <div className="rounded-2xl border border-border/10 bg-overlay/5 p-3 text-brand-fg">
                    <Icon className="h-5 w-5" />
                  </div>
                </CardHeader>
                <CardBody>
                  <CardTitle className="text-base">{item.title}</CardTitle>
                  <CardDescription className="text-sm">{item.description}</CardDescription>
                </CardBody>
              </Card>
            </motion.div>
          );
        })}
      </section>

      <section className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <Badge variant="brand" className="mb-3 w-fit">
              <Lock className="mr-1 h-3.5 w-3.5" />
              {user ? 'Your workspace' : 'Unlocked with an account'}
            </Badge>
            <h3 className="text-xl font-semibold tracking-tight sm:text-2xl">
              {user ? 'Where to go from here' : 'What sign-in unlocks'}
            </h3>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-text/72">
              {user
                ? 'You are signed in, so every surface below is open. Jump straight into the one you need.'
                : 'These three surfaces make up the product. Sign in once and they stay available for the whole session.'}
            </p>
          </div>
          {!user && (
            <Link
              to="/signin"
              className="inline-flex h-11 items-center gap-2 rounded-2xl bg-brand-500 px-5 text-sm font-medium text-white shadow-glow transition-all duration-200 hover:bg-brand-400"
            >
              Sign in
              <ArrowRight className="h-4 w-4" />
            </Link>
          )}
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-3">
          {gatedFeatures.map((feature) => {
            const Icon = feature.icon;
            // Signed out, the card points at /signin and remembers where the
            // user was headed, so signing in drops them on that exact page.
            const to = user ? feature.to : '/signin';
            const state = user ? undefined : { from: feature.to };
            return (
              <Link
                key={feature.title}
                to={to}
                state={state}
                className="group flex flex-col rounded-2xl border border-border/10 bg-overlay/5 p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-border/20 hover:bg-overlay/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
              >
                <div className="flex items-center justify-between">
                  <div className="w-fit rounded-xl bg-brand-500/15 p-2.5 text-brand-fg">
                    <Icon className="h-4 w-4" />
                  </div>
                  {!user && <Lock className="h-3.5 w-3.5 text-muted" />}
                </div>
                <p className="mt-3 text-sm font-medium text-text">{feature.title}</p>
                <p className="mt-1 text-xs leading-5 text-muted">{feature.description}</p>
                <span className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-brand-fg">
                  {user ? feature.cta : 'Sign in to open'}
                  <ArrowRight className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5" />
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-[0.95fr_1.05fr]">
        <Card className="bg-overlay/[0.03]">
          <CardHeader>
            <div>
              <Badge variant="brand" className="mb-3">
                <Layers3 className="mr-1 h-3.5 w-3.5" />
                Product flow
              </Badge>
              <CardTitle className="text-base sm:text-lg">How the experience is structured</CardTitle>
              <CardDescription className="text-sm">Minimal steps, strong hierarchy, and a clear path from discovery to decision.</CardDescription>
            </div>
          </CardHeader>
          <CardBody className="space-y-3">
            {workflow.map((step, index) => (
              <div key={step} className="flex gap-4 rounded-2xl border border-border/10 bg-overlay/5 p-4">
                <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-2xl bg-brand-500/15 text-sm font-semibold text-brand-fg">
                  {index + 1}
                </div>
                <p className="text-sm leading-6 text-text/90">{step}</p>
              </div>
            ))}
          </CardBody>
        </Card>

        <Card className="bg-overlay/[0.03]">
          <CardHeader>
            <div>
              <Badge variant="success" className="mb-3">
                <BarChart3 className="mr-1 h-3.5 w-3.5" />
                Executive summary
              </Badge>
              <CardTitle className="text-base sm:text-lg">What this dashboard is optimized for</CardTitle>
            </div>
          </CardHeader>
          <CardBody className="grid gap-3 sm:grid-cols-2">
            {[
              'Investor demos and stakeholder walkthroughs',
              'Rapid ticker exploration and signal review',
              'Clear mobile and desktop presentation',
              'Immediate understanding of the AI output',
            ].map((value) => (
              <div key={value} className="rounded-2xl border border-border/10 bg-overlay/5 p-4 text-sm leading-6 text-text/90">
                {value}
              </div>
            ))}
          </CardBody>
        </Card>
      </section>
    </div>
  );
}
