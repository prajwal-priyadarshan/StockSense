import React, { useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, Globe2, Loader2, Search, ShieldCheck, Sparkles, TrendingUp } from 'lucide-react';
import { analyzeStock } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { INDIAN_TICKERS } from '../data/tickers';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import { Sparkline } from '../components/ui/Sparkline';
import { formatCurrency, formatNumber, formatPercent, scoreLabel } from '../lib/formatters';
import { buildDemoAnalysis } from '../data/demoAnalysis';

function normalizeSymbol(input) {
  const value = input.trim().toUpperCase();
  if (!value) return '';
  if (value.includes('.NS') || value.includes('.BO')) return value;
  if (/^[A-Z0-9]+$/.test(value)) return `${value}.NS`;
  return value;
}

function validateSymbol(symbol) {
  return /^[A-Z0-9]+\.(NS|BO)$/.test(symbol);
}

function scoreBars(aiScore) {
  const values = [aiScore?.score_1d, aiScore?.score_1w, aiScore?.score_1m].map((value) => Number(value) || 0);
  const labels = ['1D', '1W', '1M'];
  return labels.map((label, index) => ({ label, value: values[index] }));
}

function ResultMetric({ title, value, tone = 'brand', subtext }) {
  return (
    <div className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-4">
      <p className="text-xs uppercase tracking-[0.24em] text-muted">{title}</p>
      <p className={`mt-3 text-2xl font-semibold ${tone === 'green' ? 'text-emerald-700 dark:text-emerald-300' : tone === 'rose' ? 'text-rose-700 dark:text-rose-300' : 'text-text'}`}>
        {value}
      </p>
      {subtext ? <p className="mt-2 text-sm leading-6 text-muted">{subtext}</p> : null}
    </div>
  );
}

function ResultSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-28 rounded-3xl" />
      <div className="grid gap-4 md:grid-cols-3">
        <Skeleton className="h-28 rounded-3xl" />
        <Skeleton className="h-28 rounded-3xl" />
        <Skeleton className="h-28 rounded-3xl" />
      </div>
      <Skeleton className="h-56 rounded-3xl" />
    </div>
  );
}

export default function Prediction() {
  const { isAuthConfigured, user, openLogin } = useAuth();
  const [symbol, setSymbol] = useState('TCS.NS');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [helper, setHelper] = useState('Search or type an Indian ticker like TCS.NS');

  const suggestions = useMemo(() => INDIAN_TICKERS.slice(0, 10), []);

  const submit = async (event) => {
    event.preventDefault();
    const normalized = normalizeSymbol(symbol);
    setError(null);
    setHelper('Analyzing live data...');

    if (!validateSymbol(normalized)) {
      setError('Enter a valid NSE or BSE ticker, for example TCS.NS or RELIANCE.BO.');
      setResult(null);
      return;
    }

    // Live analysis burns an LLM + market-data call, so it requires a signed-in
    // user (see backend/routers/stocks.py). Prompt for sign-in instead of
    // silently falling back to demo data.
    if (isAuthConfigured && !user) {
      setHelper('Sign in to run a live analysis.');
      openLogin('Sign in to run a live analysis on a real ticker.');
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      const response = await analyzeStock(normalized);
      setResult(response.data || response);
      setSymbol(normalized);
      setHelper(`Loaded live analysis for ${normalized}`);
    } catch (requestError) {
      if (requestError?.response?.status === 401) {
        setHelper('Your session expired. Sign in again to run a live analysis.');
        openLogin('Your session expired — sign in again to continue.');
        return;
      }
      const fallback = buildDemoAnalysis(normalized);
      setResult(fallback);
      setSymbol(normalized);
      setHelper(`Showing demo analysis for ${normalized}`);
    } finally {
      setLoading(false);
    }
  };

  const analysis = result?.ai_score || {};
  const stockData = result?.stock_data || {};
  const sparkValues = [analysis.score_1d ?? 0, analysis.score_1w ?? 0, analysis.score_1m ?? 0, 0.15, 0.28, 0.35, 0.42].map((value) => Number(value) || 0);

  return (
    <div className="space-y-5">
      <section className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-5 sm:p-6 lg:p-7">
        <div className="grid gap-8 lg:grid-cols-[0.95fr_1.05fr] lg:items-start">
          <div className="space-y-5">
            <Badge variant="brand" className="w-fit">
              <TrendingUp className="mr-1 h-3.5 w-3.5" />
              Realtime prediction studio
            </Badge>
            <div className="space-y-4">
              <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-[2.3rem]">Fast, readable stock analysis with a polished investor-grade presentation.</h2>
              <p className="max-w-xl text-sm leading-6 text-text/72 sm:text-base">
                Enter a ticker, validate the exchange suffix, and review the scoring summary, sentiment pulse, and recommendation in a modern decision surface.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1">
              {[
                { icon: CheckCircle2, label: 'Exchange validation', value: 'NS / BO aware' },
                { icon: Search, label: 'Autocomplete', value: 'Indian ticker suggestions' },
                { icon: ShieldCheck, label: 'Fallback ready', value: 'Demo response if live data is missing' },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.label} className="rounded-3xl border border-border/10 bg-overlay/[0.04] p-4">
                    <div className="flex items-center gap-3">
                      <div className="rounded-2xl border border-border/10 bg-overlay/5 p-2 text-brand-fg">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div>
                        <p className="text-sm font-medium">{item.label}</p>
                        <p className="text-sm text-muted">{item.value}</p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <Card className="bg-overlay/[0.03]">
            <CardHeader>
              <div>
                <Badge variant="brand" className="mb-3">
                  <Globe2 className="mr-1 h-3.5 w-3.5" />
                  Search by symbol
                </Badge>
                <CardTitle className="text-base sm:text-lg">Start with a ticker</CardTitle>
                <CardDescription className="text-sm">
                  The app accepts NSE or BSE suffixes. If you omit the suffix, it will default to <span className="font-medium text-text">.NS</span>.
                </CardDescription>
              </div>
            </CardHeader>

            <CardBody>
              <form onSubmit={submit} className="space-y-4">
                <div className="space-y-2">
                  <label className="text-sm font-medium text-text" htmlFor="ticker-input">
                    Stock ticker
                  </label>
                  <Input
                    id="ticker-input"
                    list="ticker-suggestions"
                    value={symbol}
                    onChange={(event) => setSymbol(event.target.value.toUpperCase())}
                    placeholder="TCS.NS"
                    aria-describedby="ticker-help"
                  />
                  <datalist id="ticker-suggestions">
                    {suggestions.map((ticker) => (
                      <option key={ticker.symbol} value={ticker.symbol} label={`${ticker.symbol} — ${ticker.name}`} />
                    ))}
                  </datalist>
                  <p id="ticker-help" className="text-xs leading-5 text-muted">
                    Examples: TCS.NS, RELIANCE.NS, HDFCBANK.NS, ICICIBANK.NS
                  </p>
                </div>

                {error ? (
                  <div className="flex items-start gap-3 rounded-3xl border border-rose-500/20 bg-rose-500/10 p-4 text-rose-700 dark:text-rose-100">
                    <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <p className="text-sm leading-6">{error}</p>
                  </div>
                ) : (
                  <div className="flex items-start gap-3 rounded-3xl border border-emerald-500/15 bg-emerald-500/10 p-4 text-emerald-700 dark:text-emerald-100">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <p className="text-sm leading-6">{helper}</p>
                  </div>
                )}

                <Button type="submit" className="w-full" size="lg" disabled={loading}>
                  {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                  {loading ? 'Analyzing stock...' : 'Run prediction'}
                </Button>
              </form>
            </CardBody>
          </Card>
        </div>
      </section>

      <Card className="bg-overlay/[0.03]">
        <CardHeader>
          <div>
            <Badge variant="brand" className="mb-3">
              <Sparkles className="mr-1 h-3.5 w-3.5" />
              Result preview
            </Badge>
            <CardTitle className="text-base sm:text-lg">Analysis output</CardTitle>
            <CardDescription className="text-sm">
              Clear recommendation, concise rationale, and a compact score chart that investors can scan in seconds.
            </CardDescription>
          </div>
        </CardHeader>

        <CardBody>
          {loading ? (
            <ResultSkeleton />
          ) : result ? (
            <div className="space-y-6">
              <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
                <div className="rounded-3xl border border-border/10 bg-overlay/[0.03] p-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <p className="text-xs uppercase tracking-[0.24em] text-muted">Stock</p>
                      <h3 className="mt-2 text-2xl font-semibold tracking-tight">{stockData.name || 'Demo Company'}</h3>
                      <p className="mt-1 text-sm text-muted">{stockData.symbol || symbol}</p>
                    </div>
                    <Badge variant={analysis.decision === 'buy' || analysis.decision === 'strong buy' ? 'success' : analysis.decision === 'sell' ? 'danger' : 'warning'}>
                      {analysis.decision || analysis.recommendation || 'Hold'}
                    </Badge>
                  </div>

                  <div className="mt-5 grid gap-3 sm:grid-cols-3">
                    <ResultMetric title="1D score" value={formatPercent(Number(analysis.score_1d || 0) * 100)} tone="green" />
                    <ResultMetric title="1W score" value={formatPercent(Number(analysis.score_1w || 0) * 100)} />
                    <ResultMetric title="1M score" value={formatPercent(Number(analysis.score_1m || 0) * 100)} />
                  </div>
                </div>

                <div className="rounded-3xl border border-border/10 bg-overlay/[0.03] p-5">
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <p className="text-xs uppercase tracking-[0.24em] text-muted">Confidence</p>
                      <p className="mt-2 text-3xl font-semibold">{analysis.confidence || 'medium'}</p>
                    </div>
                    <div className="rounded-3xl border border-border/10 bg-overlay/5 p-4 text-brand-fg">
                      <TrendingUp className="h-6 w-6" />
                    </div>
                  </div>
                  <div className="mt-5 rounded-3xl border border-border/10 bg-black/10 p-4">
                    <p className="text-xs uppercase tracking-[0.24em] text-muted">Signal chart</p>
                    <div className="mt-3 grid grid-cols-3 gap-3">
                      {scoreBars(analysis).map((item) => (
                        <div key={item.label} className="flex flex-col items-center gap-2 rounded-2xl border border-border/10 bg-overlay/5 p-3">
                          <div className="flex h-28 w-full items-end rounded-2xl bg-black/20 p-2">
                            <div
                              className={`w-full rounded-2xl ${item.value >= 0 ? 'bg-emerald-400/80' : 'bg-rose-400/80'}`}
                              style={{ height: `${Math.max(10, Math.min(100, Math.abs(item.value) * 120 + 14))}%` }}
                            />
                          </div>
                          <p className="text-xs uppercase tracking-[0.24em] text-muted">{item.label}</p>
                          <p className="text-sm font-semibold text-text">{item.value.toFixed(2)}</p>
                        </div>
                      ))}
                    </div>
                    <Sparkline values={sparkValues} className="mt-4 h-14 w-full" stroke="#6b7c98" />
                  </div>
                </div>
              </div>

                <div className="grid gap-4 md:grid-cols-3">
                <ResultMetric title="Market price" value={formatCurrency(stockData.price || stockData.current_price)} subtext="Latest price surfaced by the backend or demo dataset." />
                <ResultMetric title="Signal label" value={scoreLabel(analysis.score_1m)} subtext="Human-readable interpretation of the long-term score." />
                <ResultMetric title="Tickers supported" value={formatNumber(INDIAN_TICKERS.length)} subtext="Autocomplete uses a curated list of Indian names and suffixes." />
              </div>

              <div className="grid gap-4 lg:grid-cols-[1.05fr_0.95fr]">
                <Card className="bg-overlay/[0.03]">
                  <CardHeader>
                    <div>
                      <p className="text-xs uppercase tracking-[0.24em] text-muted">Rationale</p>
                      <CardTitle className="mt-2">What the AI is seeing</CardTitle>
                    </div>
                  </CardHeader>
                  <CardBody>
                    <p className="text-sm leading-7 text-text/90">
                      {analysis.rationale || analysis.analysis_summary || 'The model has not returned a rationale yet. Try another ticker or use the demo fallback to see the production-style presentation.'}
                    </p>
                  </CardBody>
                </Card>

                <Card className="bg-overlay/[0.03]">
                  <CardHeader>
                    <div>
                      <p className="text-xs uppercase tracking-[0.24em] text-muted">Context</p>
                      <CardTitle className="mt-2">Stock metadata</CardTitle>
                    </div>
                  </CardHeader>
                  <CardBody className="space-y-3">
                    {[
                      ['Exchange', stockData.exchange || 'NSE'],
                      ['Sector', stockData.sector || 'Technology'],
                      ['Symbol', stockData.symbol || symbol],
                      ['Source', result?.stock_data?.demo ? 'Demo fallback' : 'Live backend'],
                    ].map(([label, value]) => (
                      <div key={label} className="flex items-center justify-between rounded-2xl border border-border/10 bg-black/10 px-4 py-3">
                        <span className="text-sm text-muted">{label}</span>
                        <span className="text-sm font-medium text-text">{value}</span>
                      </div>
                    ))}
                  </CardBody>
                </Card>
              </div>
            </div>
          ) : (
            <div className="rounded-3xl border border-dashed border-border/15 bg-overlay/[0.03] p-8 text-center">
              <p className="text-lg font-semibold">Ready for a ticker</p>
              <p className="mx-auto mt-2 max-w-2xl text-sm leading-6 text-muted">
                Enter an Indian stock symbol, choose from the autocomplete suggestions, and the screen will render a compact analysis view with scores, confidence, and a recommendation.
              </p>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
