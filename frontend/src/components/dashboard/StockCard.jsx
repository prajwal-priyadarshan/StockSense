import React from 'react';
import { ArrowUpRight, IndianRupee, Building2, TrendingUp } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Sparkline } from '../ui/Sparkline';
import { formatCompactCurrency, formatCurrency } from '../../lib/formatters';
import { cn } from '../../lib/utils';

function getTrendColor(change) {
  const value = Number(change) || 0;
  if (value > 0) return 'text-emerald-700 dark:text-emerald-300';
  if (value < 0) return 'text-rose-700 dark:text-rose-300';
  return 'text-muted';
}

export default function StockCard({ stock }) {
  const change = Number(stock.change ?? stock.day_change ?? 0);
  const price = stock.price ?? stock.last_price ?? stock.current_price;
  const values = [100, 104, 101, 106, 109, 108, 113, 117, 114, 118];

  return (
    <Card className="group relative overflow-hidden transition-all duration-300 hover:-translate-y-1 hover:shadow-glow">
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-border/30 to-transparent" />
      <CardHeader>
        <div>
          <Badge variant="brand" className="mb-3">
            {stock.exchange || 'NSE'}
          </Badge>
          <CardTitle className="flex items-center gap-2 text-xl">
            {stock.name}
            <ArrowUpRight className="h-4 w-4 text-brand-fg opacity-0 transition-opacity duration-200 group-hover:opacity-100" />
          </CardTitle>
          <CardDescription className="mt-1">{stock.symbol}</CardDescription>
        </div>
        <div className="rounded-2xl border border-border/10 bg-overlay/5 p-3 text-right">
          <div className="flex items-center gap-1 text-xs uppercase tracking-[0.24em] text-muted">
            <IndianRupee className="h-3.5 w-3.5" />
            Price
          </div>
          <p className="mt-1 text-lg font-semibold">{formatCurrency(price)}</p>
          <p className={cn('text-sm font-medium', getTrendColor(change))}>{change > 0 ? '+' : ''}{change.toFixed(2)}%</p>
        </div>
      </CardHeader>

      <CardBody>
        <div className="flex items-center justify-between gap-4 rounded-2xl border border-border/10 bg-overlay/5 p-4">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-brand-500/15 p-3 text-brand-fg">
              <Building2 className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs uppercase tracking-[0.24em] text-muted">Sector</p>
              <p className="mt-1 font-medium">{stock.sector || 'Diversified'}</p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-xs uppercase tracking-[0.24em] text-muted">Market cap</p>
            <p className="mt-1 font-medium">{formatCompactCurrency(stock.market_cap)}</p>
          </div>
        </div>

        <div className="rounded-2xl border border-border/10 bg-overlay/5 p-4">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-sm font-medium text-text">Momentum snapshot</p>
            <TrendingUp className={cn('h-4 w-4', getTrendColor(change))} />
          </div>
          <Sparkline values={values} className="h-12 w-full" stroke={change >= 0 ? '#34d399' : '#fb7185'} />
        </div>

        <Link
          to={`/stock/${stock.symbol}`}
          className="inline-flex items-center gap-2 text-sm font-medium text-brand-fg transition-colors hover:text-brand-fg-strong"
        >
          View AI analysis
          <ArrowUpRight className="h-4 w-4" />
        </Link>
      </CardBody>
    </Card>
  );
}
