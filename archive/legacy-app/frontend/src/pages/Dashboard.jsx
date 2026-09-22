import React, { useMemo, useState, useDeferredValue } from 'react';
import { AlertTriangle, ArrowUpRight, Filter, RefreshCcw, Search, Sparkles, TrendingUp } from 'lucide-react';
import { getStocks, getTopPicks } from '../services/api';
import StockCard from '../components/dashboard/StockCard';
import TopPicks from '../components/dashboard/TopPicks';
import { DEMO_STOCKS } from '../data/tickers';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Input } from '../components/ui/Input';
import { FieldLabel } from '../components/ui/Label';
import { Skeleton } from '../components/ui/Skeleton';
import { formatCompactCurrency, formatNumber } from '../lib/formatters';

const sortOptions = [
  { value: 'market_cap', label: 'Market cap' },
  { value: 'price', label: 'Price' },
  { value: 'name', label: 'Name' },
];

function demoTopPicksFromStocks(stocks) {
  return stocks.slice(0, 3).map((stock, index) => ({
    stock_symbol: stock.symbol,
    long_term_score: 0.85 - index * 0.14,
    recommendation: index === 0 ? 'Strong Buy' : index === 1 ? 'Buy' : 'Hold',
  }));
}

function DashboardStat({ title, value, description, icon: Icon, tone = 'brand' }) {
  return (
    <Card className="relative overflow-hidden">
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-border/30 to-transparent" />
      <CardBody className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <FieldLabel>{title}</FieldLabel>
            <p className="mt-2 font-mono text-3xl font-medium tracking-tight">{value}</p>
          </div>
          <div className={`rounded-2xl border border-border/10 p-3 ${tone === 'green' ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300' : 'bg-brand-500/10 text-brand-fg'}`}>
            <Icon className="h-5 w-5" />
          </div>
        </div>
        <p className="text-sm leading-6 text-muted">{description}</p>
      </CardBody>
    </Card>
  );
}

function DashboardSkeleton() {
  return (
    <div className="grid gap-4 xl:grid-cols-3">
      <Skeleton className="h-36 rounded-3xl" />
      <Skeleton className="h-36 rounded-3xl" />
      <Skeleton className="h-36 rounded-3xl" />
      <Skeleton className="h-64 rounded-3xl xl:col-span-3" />
      <Skeleton className="h-64 rounded-3xl xl:col-span-3" />
    </div>
  );
}

export default function Dashboard() {
  const [stocks, setStocks] = useState(DEMO_STOCKS);
  const [topPicks, setTopPicks] = useState(demoTopPicksFromStocks(DEMO_STOCKS));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const [sortBy, setSortBy] = useState('market_cap');
  const deferredQuery = useDeferredValue(query);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [stocksResponse, picksResponse] = await Promise.all([getStocks(), getTopPicks()]);
      setStocks(Array.isArray(stocksResponse.data) ? stocksResponse.data : []);
      setTopPicks(Array.isArray(picksResponse.data) ? picksResponse.data : []);
    } catch (err) {
      setStocks(DEMO_STOCKS);
      setTopPicks(demoTopPicksFromStocks(DEMO_STOCKS));
      setError(err?.message || 'Failed to load live data. Showing demo data instead.');
    } finally {
      setLoading(false);
    }
  };

  const activeStocks = stocks.length ? stocks : DEMO_STOCKS;

  const filteredStocks = useMemo(() => {
    const normalized = deferredQuery.trim().toLowerCase();
    const filtered = activeStocks.filter((stock) => {
      const haystack = `${stock.symbol} ${stock.name} ${stock.sector || ''} ${stock.exchange || ''}`.toLowerCase();
      return !normalized || haystack.includes(normalized);
    });

    const sorted = [...filtered].sort((left, right) => {
      if (sortBy === 'name') return String(left.name || '').localeCompare(String(right.name || ''));
      const leftValue = Number(left[sortBy] ?? 0);
      const rightValue = Number(right[sortBy] ?? 0);
      return rightValue - leftValue;
    });

    return sorted;
  }, [activeStocks, deferredQuery, sortBy]);

  const displayTopPicks = topPicks.length ? topPicks : demoTopPicksFromStocks(activeStocks);
  const sectors = new Set(activeStocks.map((stock) => stock.sector).filter(Boolean));
  const averageMarketCap = activeStocks.length
    ? activeStocks.reduce((sum, stock) => sum + Number(stock.market_cap || 0), 0) / activeStocks.length
    : 0;

  return (
    <div className="space-y-5">
      <section className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-7">
        <div className="grid gap-8 lg:grid-cols-[1.35fr_0.9fr] lg:items-end">
          <div className="space-y-5">
            <Badge variant="brand" className="w-fit">
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              Investor demo mode
            </Badge>
            <div className="space-y-4">
              <h2 className="max-w-3xl font-mono text-3xl font-medium tracking-tight text-balance sm:text-[2.2rem]">
                A premium dashboard for Indian stock intelligence, built for fast decisions.
              </h2>
              <p className="max-w-2xl text-sm leading-6 text-text/70 sm:text-base">
                Search the universe, review live scoring, and jump directly into a stock analysis with a polished workflow designed for demos and real usage.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <Button onClick={fetchData} variant="primary" size="lg">
                <RefreshCcw className="h-4 w-4" />
                Load live data
              </Button>
              <Button variant="secondary" size="lg" onClick={() => window.scrollTo({ top: 900, behavior: 'smooth' })}>
                <TrendingUp className="h-4 w-4" />
                Explore stocks
              </Button>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
            <DashboardStat
              title="Tracked names"
              value={formatNumber(activeStocks.length)}
              description="Stocks in the current view. Live data loads only when you request it."
              icon={Sparkles}
            />
            <DashboardStat
              title="Distinct sectors"
              value={formatNumber(sectors.size)}
              description="A compact view of the sector spread across the watchlist."
              icon={Filter}
              tone="green"
            />
          </div>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        <DashboardStat
          title="Average market cap"
          value={formatCompactCurrency(averageMarketCap)}
          description="Useful for quickly judging whether the current view is skewed toward large-cap ideas."
          icon={ArrowUpRight}
        />
        <DashboardStat
          title="Top pick feed"
          value={formatNumber(displayTopPicks.length)}
          description="Live or fallback recommendations surfaced by the scoring pipeline."
          icon={TrendingUp}
        />
        <DashboardStat
          title="Search mode"
          value={deferredQuery ? 'Filtered' : 'All stocks'}
          description="Type a ticker, company, sector, or exchange suffix to narrow the view."
          icon={Search}
          tone="green"
        />
      </div>

      <Card className="bg-overlay/[0.03]">
        <CardHeader className="flex-col gap-4 lg:flex-row lg:items-end">
          <div>
            <Badge variant="brand" className="mb-3">
              <Search className="mr-1 h-3.5 w-3.5" />
              Filter and sort
            </Badge>
            <CardTitle className="text-base sm:text-lg">Universe explorer</CardTitle>
            <CardDescription className="text-sm">Search the portfolio, switch sort order, and open any stock to jump into analysis instantly.</CardDescription>
          </div>

          <div className="grid w-full gap-3 lg:max-w-xl lg:grid-cols-[1fr_180px]">
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search TCS.NS, banking, IT, or NSE"
              aria-label="Search stocks"
            />
            <select
              value={sortBy}
              onChange={(event) => setSortBy(event.target.value)}
              className="h-12 rounded-2xl border border-border/10 bg-overlay/5 px-4 text-sm text-text outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-500/20"
            >
              {sortOptions.map((option) => (
                <option key={option.value} value={option.value} className="bg-panel text-text">
                  Sort by {option.label}
                </option>
              ))}
            </select>
          </div>
        </CardHeader>

        {loading ? (
          <DashboardSkeleton />
        ) : (
          <div className="space-y-4">
            {error ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-rose-500/20 bg-rose-500/10 p-4 text-rose-700 dark:text-rose-100">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <p className="text-sm leading-6">{error}</p>
                </div>
                <Button variant="secondary" size="sm" onClick={fetchData}>
                  Retry
                </Button>
              </div>
            ) : null}

            {filteredStocks.length ? (
              <div className="grid gap-4 xl:grid-cols-2 2xl:grid-cols-3">
                {filteredStocks.map((stock) => (
                  <StockCard key={stock.symbol} stock={stock} />
                ))}
              </div>
            ) : (
              <div className="rounded-3xl border border-border/10 bg-overlay/5 p-8 text-center">
                <p className="text-lg font-semibold">No stocks match your search</p>
                <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-muted">
                  Try a different ticker, sector, or exchange suffix. You can also clear the filter to return to the full universe.
                </p>
              </div>
            )}
          </div>
        )}
      </Card>

      <TopPicks stocks={displayTopPicks} />
    </div>
  );
}
