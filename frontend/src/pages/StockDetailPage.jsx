import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { AlertTriangle, RefreshCcw, Sparkles, TrendingUp } from 'lucide-react';
import { analyzeStock, getLatestAnalysis, getPrices } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { StockPriceChart } from '../components/charts/StockPriceChart';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Skeleton } from '../components/ui/Skeleton';
import { Sparkline } from '../components/ui/Sparkline';
import { formatCurrency, scoreLabel } from '../lib/formatters';
import { buildDemoAnalysis } from '../data/demoAnalysis';

function DetailSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-40 rounded-3xl" />
      <div className="grid gap-4 md:grid-cols-3">
        <Skeleton className="h-28 rounded-3xl" />
        <Skeleton className="h-28 rounded-3xl" />
        <Skeleton className="h-28 rounded-3xl" />
      </div>
      <Skeleton className="h-60 rounded-3xl" />
    </div>
  );
}

function ScoreChip({ label, value }) {
  return (
    <div className="rounded-2xl border border-border/10 bg-black/10 px-4 py-3 text-center">
      <p className="text-xs uppercase tracking-[0.24em] text-muted">{label}</p>
      <p className="mt-2 text-lg font-semibold">{Number(value || 0).toFixed(2)}</p>
    </div>
  );
}

function FactRow({ label, value }) {
  return (
    <div className="flex items-center justify-between rounded-2xl border border-border/10 bg-overlay/5 px-4 py-3">
      <span className="text-sm text-muted">{label}</span>
      <span className="text-sm font-medium text-text">{value ?? '—'}</span>
    </div>
  );
}

export default function StockDetailPage() {
  const { symbol } = useParams();
  const { isAuthConfigured, user, openLogin } = useAuth();
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [prices, setPrices] = useState(null);
  const [pricesLoading, setPricesLoading] = useState(false);
  const [pricesError, setPricesError] = useState(null);
  const pollIntervalRef = useRef(null);

  // Public, cache-only read - no LLM call, so this is safe to run for anyone
  // (including on first page load, before we know if they're signed in).
  const loadAnalysis = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await getLatestAnalysis(symbol);
      setAnalysis(response.data || response);
    } catch (requestError) {
      setAnalysis(buildDemoAnalysis(symbol));
      if (requestError?.response?.status !== 404) {
        setError(requestError?.message || 'Could not load stored analysis. Showing demo data instead.');
      }
    } finally {
      setLoading(false);
    }
  }, [symbol]);

  // Gated: forces a fresh LLM + market-data pass (see backend/routers/stocks.py),
  // so it requires a signed-in user.
  const refreshLiveAnalysis = useCallback(async () => {
    if (isAuthConfigured && !user) {
      openLogin('Sign in to run a fresh live analysis for this stock.');
      return;
    }

    setRefreshing(true);
    setError(null);

    try {
      const response = await analyzeStock(symbol);
      setAnalysis(response.data || response);
    } catch (requestError) {
      if (requestError?.response?.status === 401) {
        openLogin('Your session expired — sign in again to continue.');
      } else {
        setError(requestError?.message || 'Could not run a live analysis right now.');
      }
    } finally {
      setRefreshing(false);
    }
  }, [symbol, isAuthConfigured, user, openLogin]);

  const loadPrices = useCallback(async () => {
    setPricesLoading(true);
    setPricesError(null);

    try {
      const response = await getPrices(symbol, 7);
      setPrices(response.data?.data || response.data || response);
    } catch (err) {
      console.error('Error loading prices:', err);
      setPricesError('Could not load price data');
    } finally {
      setPricesLoading(false);
    }
  }, [symbol]);

  useEffect(() => {
    loadAnalysis();
    loadPrices();
  }, [loadAnalysis, loadPrices]);

  // Set up polling for price updates every 60 seconds
  useEffect(() => {
    pollIntervalRef.current = setInterval(() => {
      loadPrices();
    }, 60000); // Poll every 60 seconds

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [loadPrices]);

  const stock = analysis?.stock_data || {};
  const score = analysis?.ai_score || {};
  const sparkValues = [score.score_1d ?? 0, score.score_1w ?? 0, score.score_1m ?? 0, 0.18, 0.22, 0.31, 0.38].map((value) => Number(value) || 0);

  return (
    <div className="space-y-5">
      <section className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="space-y-4">
            <Badge variant="brand" className="w-fit">
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              Stock detail
            </Badge>
            <div>
              <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-[2.35rem]">{stock.name || symbol}</h2>
              <p className="mt-2 text-sm text-text/72 sm:text-base">
                {stock.symbol || symbol} · {stock.exchange || 'NSE'} · {stock.sector || 'Sector unavailable'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Button variant="secondary" onClick={refreshLiveAnalysis} disabled={refreshing}>
              <RefreshCcw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
              {refreshing ? 'Running live analysis...' : 'Run live analysis'}
            </Button>
            <Button variant="primary" onClick={() => window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' })}>
              <TrendingUp className="h-4 w-4" />
              Explore details
            </Button>
          </div>
        </div>
      </section>

      {loading ? (
        <DetailSkeleton />
      ) : analysis ? (
        <div className="space-y-6">
          {error ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-rose-500/20 bg-rose-500/10 p-4 text-rose-700 dark:text-rose-100">
              <div className="flex items-start gap-3">
                <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                <p className="text-sm leading-6">{error}</p>
              </div>
              <Button variant="secondary" size="sm" onClick={refreshLiveAnalysis} disabled={refreshing}>
                Try again
              </Button>
            </div>
          ) : null}
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardBody>
                <p className="text-xs uppercase tracking-[0.24em] text-muted">Last traded price</p>
                <p className="mt-2 text-2xl font-semibold sm:text-3xl">{formatCurrency(stock.price || stock.current_price)}</p>
                <p className="mt-1 text-sm text-muted">Most recent quote surfaced by the backend or demo fallback</p>
              </CardBody>
            </Card>
            <Card>
              <CardBody>
                <p className="text-xs uppercase tracking-[0.24em] text-muted">Action</p>
                <p className="mt-2 text-2xl font-semibold sm:text-3xl">{score.decision || score.recommendation || 'Hold'}</p>
                <p className="mt-1 text-sm text-muted">Long-term interpretation: {scoreLabel(score.score_1m)}</p>
              </CardBody>
            </Card>
            <Card>
              <CardBody>
                <p className="text-xs uppercase tracking-[0.24em] text-muted">Confidence level</p>
                <p className="mt-2 text-2xl font-semibold sm:text-3xl">{score.confidence || 'medium'}</p>
                <p className="mt-1 text-sm text-muted">Confidence reported by the latest analysis pass</p>
              </CardBody>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.15fr_0.85fr]">
            <Card className="bg-overlay/[0.03]">
              <CardHeader>
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-muted">Signal breakdown</p>
                  <CardTitle className="mt-2 text-base sm:text-lg">1D, 1W, and 1M score snapshot</CardTitle>
                  <CardDescription>
                    These values show the model&apos;s short-term, medium-term, and longer-term directional bias.
                  </CardDescription>
                </div>
              </CardHeader>
              <CardBody>
                <div className="grid gap-3 sm:grid-cols-3">
                  <ScoreChip label="1D" value={score.score_1d} />
                  <ScoreChip label="1W" value={score.score_1w} />
                  <ScoreChip label="1M" value={score.score_1m} />
                </div>
                <div className="rounded-3xl border border-border/10 bg-black/10 p-4">
                  <Sparkline values={sparkValues} className="h-16 w-full" stroke="#6b7c98" />
                </div>
              </CardBody>
            </Card>

            <Card className="bg-overlay/[0.03]">
              <CardHeader>
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-muted">Stock facts</p>
                  <CardTitle className="mt-2 text-base sm:text-lg">More precise stock details</CardTitle>
                </div>
              </CardHeader>
              <CardBody className="space-y-3">
                {[
                  ['Symbol', stock.symbol || symbol],
                  ['Exchange', stock.exchange || 'NSE'],
                  ['Sector', stock.sector || 'Technology'],
                  ['Source', analysis?.stock_data?.demo ? 'Demo fallback' : analysis?.cached ? 'Stored analysis' : 'Live analysis'],
                  ['Price source', stock.price || stock.current_price ? 'Latest quote available' : 'Not provided'],
                ].map(([label, value]) => (
                  <FactRow key={label} label={label} value={value} />
                ))}
              </CardBody>
            </Card>
          </div>

          <StockPriceChart data={prices} loading={pricesLoading} error={pricesError} />

          <Card className="bg-overlay/[0.03]">
            <CardHeader>
              <div>
                <p className="text-xs uppercase tracking-[0.24em] text-muted">Rationale</p>
                <CardTitle className="mt-2 text-base sm:text-lg">Why the model reached this view</CardTitle>
              </div>
            </CardHeader>
            <CardBody>
              <p className="max-w-4xl text-sm leading-7 text-text/90">
                {score.rationale || score.analysis_summary || 'No rationale has been returned yet. Try another ticker or keep the demo fallback to showcase the layout.'}
              </p>
            </CardBody>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
