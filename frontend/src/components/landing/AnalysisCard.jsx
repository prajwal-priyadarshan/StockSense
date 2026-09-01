import React from 'react';
import { Activity, MessagesSquare, Newspaper } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Sparkline } from '../ui/Sparkline';
import { formatCurrency, formatPercent } from '../../lib/formatters';
import { cn } from '../../lib/utils';
import { ScoreBar } from './primitives';
import {
  SAMPLE_BREAKDOWN,
  SAMPLE_CONFIDENCE,
  SAMPLE_DECISION,
  SAMPLE_EXPLANATION,
  SAMPLE_HORIZONS,
  SAMPLE_STOCK,
} from './sampleAnalysis';

const META = [
  { icon: Newspaper, label: '14 news items' },
  { icon: MessagesSquare, label: '38 Reddit mentions' },
  { icon: Activity, label: '6 technical indicators' },
];

function Header() {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <p className="text-base font-semibold tracking-tight text-text">{SAMPLE_STOCK.symbol}</p>
        <p className="text-xs text-muted">
          {SAMPLE_STOCK.name} · {SAMPLE_STOCK.exchange}
        </p>
      </div>
      <Badge variant="success" className="flex-shrink-0">
        {SAMPLE_DECISION} · {SAMPLE_CONFIDENCE}
      </Badge>
    </div>
  );
}

function PriceRow({ withSparkline = true }) {
  return (
    <div className="mt-5 flex items-end justify-between gap-4">
      <div>
        <p className="text-2xl font-semibold tracking-tight tabular-nums text-text">
          {formatCurrency(SAMPLE_STOCK.price)}
        </p>
        <p className="mt-1 text-xs font-medium text-emerald-600 dark:text-emerald-300">
          +{formatPercent(SAMPLE_STOCK.changePct)} today
        </p>
      </div>
      {withSparkline && <Sparkline values={SAMPLE_STOCK.priceSeries} className="h-12 w-32 sm:w-40" />}
    </div>
  );
}

function Horizons() {
  return (
    <div className="mt-6 space-y-3">
      {SAMPLE_HORIZONS.map((horizon, index) => (
        <ScoreBar key={horizon.key} label={horizon.key} value={horizon.value} delay={0.15 + index * 0.1} />
      ))}
    </div>
  );
}

// AI signal is never conveyed by color alone: the BUY badge always carries
// the confidence text, and every breakdown row pairs its bar with a numeric
// value — colorblind and screen-reader users get the same information.
export function AnalysisCard({ size = 'compact', className }) {
  if (size === 'large') {
    return (
      <div className={cn('glass-panel-strong rounded-3xl p-6 sm:p-8', className)}>
        <p className="text-xs uppercase tracking-[0.24em] text-muted">Sample analysis · illustrative output</p>
        <div className="mt-4 grid gap-8 lg:grid-cols-2 lg:items-start">
          <div>
            <Header />
            <PriceRow withSparkline={false} />
            <Horizons />
          </div>

          <div>
            <p className="text-xs uppercase tracking-[0.24em] text-muted">Signal breakdown</p>
            <div className="mt-4 space-y-3.5">
              {SAMPLE_BREAKDOWN.map((signal, index) => (
                <ScoreBar key={signal.key} label={signal.key} value={signal.value} delay={0.2 + index * 0.1} />
              ))}
            </div>
          </div>
        </div>

        <p className="mt-6 rounded-2xl border border-border/10 bg-overlay/5 p-4 text-sm leading-6 text-text/85">
          {SAMPLE_EXPLANATION}
        </p>

        <div className="mt-4 flex flex-wrap gap-2">
          {META.map((item) => {
            const Icon = item.icon;
            return (
              <span
                key={item.label}
                className="inline-flex items-center gap-1.5 rounded-full border border-border/10 bg-overlay/5 px-3 py-1.5 text-xs text-muted"
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {item.label}
              </span>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div className={cn('glass-panel-strong rounded-3xl p-5 sm:p-6', className)}>
      <p className="text-xs uppercase tracking-[0.24em] text-muted">Sample output</p>
      <div className="mt-3">
        <Header />
      </div>
      <PriceRow />
      <Horizons />

      <div className="mt-6 space-y-2 border-t border-border/10 pt-5">
        {SAMPLE_BREAKDOWN.map((signal) => (
          <div key={signal.key} className="flex items-center justify-between text-xs">
            <span className="text-muted">{signal.key}</span>
            <span className="font-medium tabular-nums text-text/85">+{signal.value.toFixed(2)}</span>
          </div>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {META.map((item) => {
          const Icon = item.icon;
          return (
            <span
              key={item.label}
              className="inline-flex items-center gap-1.5 rounded-full border border-border/10 bg-overlay/5 px-2.5 py-1 text-[11px] text-muted"
            >
              <Icon className="h-3 w-3" aria-hidden="true" />
              {item.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}
