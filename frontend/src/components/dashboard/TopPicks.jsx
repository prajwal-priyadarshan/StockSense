import React from 'react';
import { ArrowRight, BadgeCheck, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge } from '../ui/Badge';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../ui/Card';
import { Sparkline } from '../ui/Sparkline';
import { cn } from '../../lib/utils';

function recommendationVariant(text = '') {
  const value = text.toLowerCase();
  if (value.includes('buy') || value.includes('bull')) return 'success';
  if (value.includes('sell') || value.includes('bear')) return 'danger';
  if (value.includes('hold')) return 'warning';
  return 'brand';
}

export default function TopPicks({ stocks = [] }) {
  if (!stocks.length) {
    return (
      <Card>
        <CardHeader>
          <div>
            <Badge variant="brand" className="mb-3">
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              Top picks
            </Badge>
            <CardTitle>No signal snapshots yet</CardTitle>
            <CardDescription>
              Once the pipeline has scored a few stocks, the strongest names will appear here with score momentum and conviction.
            </CardDescription>
          </div>
        </CardHeader>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <Badge variant="brand" className="mb-3">
            <BadgeCheck className="mr-1 h-3.5 w-3.5" />
            Top AI picks
          </Badge>
          <CardTitle>Highest conviction opportunities</CardTitle>
          <CardDescription>Ranking based on the latest long-term AI score and recommendation strength.</CardDescription>
        </div>
      </CardHeader>

      <CardBody className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {stocks.map((stock, index) => {
          const symbol = stock.stock_symbol || stock.symbol || stock.ticker || '—';
          const recommendation = stock.recommendation || stock.decision || 'Hold';
          const score = Number(stock.long_term_score ?? stock.score_1m ?? stock.score ?? 0);
          const miniTrend = [0.25, 0.34, 0.31, 0.39, 0.41, 0.44, 0.5, 0.48, 0.53];

          return (
            <Link
              key={`${symbol}-${index}`}
              to={`/stock/${symbol}`}
              className="group rounded-3xl border border-border/10 bg-overlay/[0.04] p-4 transition-all duration-300 hover:-translate-y-1 hover:bg-overlay/[0.07] hover:shadow-glow"
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-sm font-semibold text-text">{symbol}</p>
                  <p className="mt-1 text-xs uppercase tracking-[0.24em] text-muted">#{index + 1}</p>
                </div>
                <Badge variant={recommendationVariant(recommendation)}>{recommendation}</Badge>
              </div>

              <div className="mt-4 flex items-end justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-muted">Long-term score</p>
                  <p className={cn('mt-2 text-2xl font-semibold', score >= 0 ? 'text-emerald-700 dark:text-emerald-300' : 'text-rose-700 dark:text-rose-300')}>
                    {score >= 0 ? '+' : ''}
                    {score.toFixed(2)}
                  </p>
                </div>
                <ArrowRight className="h-5 w-5 text-brand-fg transition-transform duration-200 group-hover:translate-x-1" />
              </div>

              <div className="mt-4 rounded-2xl border border-border/10 bg-black/10 p-3">
                <Sparkline values={miniTrend} className="h-10 w-full" stroke="#ab978c" />
              </div>
            </Link>
          );
        })}
      </CardBody>
    </Card>
  );
}
