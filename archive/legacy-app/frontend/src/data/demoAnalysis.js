import { INDIAN_TICKERS } from './tickers';

function hashString(value) {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return hash;
}

function numberInRange(seed, min, max) {
  const normalized = (seed % 1000) / 1000;
  return min + (max - min) * normalized;
}

function pickTicker(symbol) {
  const fallback = INDIAN_TICKERS.find((ticker) => ticker.symbol === symbol) || INDIAN_TICKERS[0];
  return fallback || { symbol, name: symbol, exchange: 'NSE', sector: 'Technology' };
}

export function buildDemoAnalysis(symbol) {
  const normalized = (symbol || 'TCS.NS').trim().toUpperCase();
  const ticker = pickTicker(normalized);
  const seed = hashString(normalized);
  const score1d = numberInRange(seed, -0.2, 0.35);
  const score1w = numberInRange(seed * 3, -0.1, 0.55);
  const score1m = numberInRange(seed * 7, 0.15, 0.78);

  const decision = score1m > 0.55 ? 'buy' : score1m < 0.3 ? 'hold' : 'hold';
  const confidence = score1m > 0.6 ? 'high' : score1m > 0.4 ? 'medium' : 'low';

  return {
    stock_data: {
      symbol: normalized,
      name: ticker.name,
      exchange: ticker.exchange,
      sector: ticker.sector,
      price: Math.round(numberInRange(seed * 11, 850, 4200) * 100) / 100,
      demo: true,
    },
    ai_score: {
      score_1d: Math.round(score1d * 100) / 100,
      score_1w: Math.round(score1w * 100) / 100,
      score_1m: Math.round(score1m * 100) / 100,
      decision,
      confidence,
      rationale:
        score1m > 0.5
          ? 'Momentum is constructive with supportive sentiment and a stable medium-term bias.'
          : 'Short-term sentiment is mixed, so the model is staying measured until confirmation improves.',
      analysis_summary: 'Demo analysis generated locally so the UI stays usable even when the backend is offline.',
    },
  };
}
