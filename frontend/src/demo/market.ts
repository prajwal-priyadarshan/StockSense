/**
 * The invented market behind illustration mode. The symbols are real Nifty 50 names, used only as
 * labels. Every price, view and figure comes from a seeded generator, so the pages look the same on
 * each visit and none of it describes the real company.
 */
import type { Belief, DailyClose, Forecast, Quote, ScenarioProbs } from "../types/api";

export const HORIZONS = [1, 5, 20] as const;
export const BASE_RATES: ScenarioProbs = { rerate: 0.16, range: 0.68, derate: 0.16 };

/** `lean` runs from -1 (everything points down) to +1 (everything points up). */
export interface Company {
  symbol: string;
  start: number;
  lean: number;
  vol: number;
}

export const COMPANIES: Company[] = [
  { symbol: "HDFCBANK", start: 1640, lean: 0.9, vol: 0.012 },
  { symbol: "TCS", start: 3420, lean: 0.65, vol: 0.014 },
  { symbol: "SUNPHARMA", start: 1720, lean: 0.45, vol: 0.013 },
  { symbol: "MARUTI", start: 11480, lean: 0.3, vol: 0.016 },
  { symbol: "NTPC", start: 342, lean: 0.12, vol: 0.017 },
  { symbol: "INFY", start: 1560, lean: 0.04, vol: 0.009 },
  { symbol: "ULTRACEMCO", start: 10975, lean: 0, vol: 0.011 },
  { symbol: "BHARTIARTL", start: 1540, lean: -0.05, vol: 0.012 },
  { symbol: "BAJFINANCE", start: 6720, lean: -0.25, vol: 0.018 },
  { symbol: "ASIANPAINT", start: 2410, lean: -0.45, vol: 0.019 },
  { symbol: "RELIANCE", start: 1388, lean: -0.7, vol: 0.015 },
  { symbol: "TATASTEEL", start: 148, lean: -0.88, vol: 0.021 },
];

export function companyFor(symbol: string): Company | undefined {
  return COMPANIES.find((c) => c.symbol === symbol.toUpperCase());
}

/** Mulberry32 over a string seed: small, repeatable, and good enough for drawing sample data. */
export function seeded(seed: string): () => number {
  let a = 2166136261;
  for (const ch of seed) a = Math.imul(a ^ ch.charCodeAt(0), 16777619);
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

function isWeekend(d: Date): boolean {
  return d.getUTCDay() === 0 || d.getUTCDay() === 6;
}

/** The `count` weekdays ending on or before yesterday, oldest first. */
export function pastSessions(count: number, now: Date = new Date()): string[] {
  const days: string[] = [];
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  while (days.length < count) {
    d.setUTCDate(d.getUTCDate() - 1);
    if (!isWeekend(d)) days.unshift(iso(d));
  }
  return days;
}

export function addSessions(day: string, count: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  for (let left = count; left > 0; ) {
    d.setUTCDate(d.getUTCDate() + 1);
    if (!isWeekend(d)) left -= 1;
  }
  return iso(d);
}

export function latestSession(): string {
  return pastSessions(1)[0];
}

const round = (v: number, places = 2) => Math.round(v * 10 ** places) / 10 ** places;

export function dailyCloses(c: Company): DailyClose[] {
  const random = seeded(`${c.symbol}:prices`);
  let price = c.start;
  return pastSessions(126).map((day, i) => {
    // The drift follows the lean over the last six weeks, so the chart agrees with the agents.
    const drift = i > 96 ? c.lean * 0.0028 : (random() - 0.5) * 0.002;
    price *= Math.exp(drift + (random() - 0.5) * 2 * c.vol);
    return { day, close: round(price) };
  });
}

export function quoteFor(c: Company, horizon: number): Quote {
  const closes = dailyCloses(c);
  const last = closes[closes.length - 1].close;
  const previous = closes[closes.length - 2].close;
  const random = seeded(`${c.symbol}:quote`);
  const p = probabilities(c, horizon);
  return {
    symbol: c.symbol,
    ltp: last,
    change: round(last - previous),
    change_pct: round(((last - previous) / previous) * 100),
    volume: Math.round(200_000 + random() * 4_000_000),
    realized_vol: round(c.vol * Math.sqrt(252), 3),
    volume_z_score: round((random() - 0.4) * 3),
    belief: { horizon, ...p, no_edge: !hasEdge(c, horizon) },
    price_source: "close",
    price_as_of: `${closes[closes.length - 1].day}T10:00:00Z`,
  };
}

const REACH: Record<number, number> = { 1: 1, 5: 0.72, 20: 0.5 };
const EDGE_SHIFT = 0.05;

/** The base rate moved towards the side the stock leans; longer horizons move less. */
export function probabilities(c: Company, horizon: number): ScenarioProbs {
  const move = Math.abs(c.lean) * 0.3 * (REACH[horizon] ?? 0.5);
  const up = c.lean >= 0;
  const towards = BASE_RATES.rerate + move;
  const away = BASE_RATES.derate - Math.min(move * 0.35, 0.09);
  return {
    rerate: round(up ? towards : away, 3),
    range: round(1 - towards - away, 3),
    derate: round(up ? away : towards, 3),
  };
}

export function shiftOf(p: ScenarioProbs): number {
  return round(
    Math.max(
      Math.abs(p.rerate - BASE_RATES.rerate),
      Math.abs(p.range - BASE_RATES.range),
      Math.abs(p.derate - BASE_RATES.derate),
    ),
    3,
  );
}

export function hasEdge(c: Company, horizon: number): boolean {
  return shiftOf(probabilities(c, horizon)) >= EDGE_SHIFT;
}

export function noEdgeReasons(c: Company, horizon: number): string[] {
  return hasEdge(c, horizon) ? [] : ["No scenario moved 5 points or more from its base rate."];
}

const QUANTILES: [string, number][] = [
  ["0.05", -1.645],
  ["0.1", -1.282],
  ["0.25", -0.674],
  ["0.5", 0],
  ["0.75", 0.674],
  ["0.9", 1.282],
  ["0.95", 1.645],
];

export function forecastsFor(c: Company): Forecast[] {
  const closes = dailyCloses(c);
  const { day, close } = closes[closes.length - 1];
  return HORIZONS.map((horizon) => {
    const sigma = c.vol * 0.8 * Math.sqrt(horizon);
    const centre = c.lean * 0.0012 * horizon;
    return {
      forecast_id: `demo-${c.symbol}-${horizon}`,
      model: "belief_v1",
      horizon,
      issue_date: day,
      maturity_date: addSessions(day, horizon),
      issue_close: close,
      price_quantiles: Object.fromEntries(QUANTILES.map(([q, z]) => [q, round(close * Math.exp(centre + z * sigma))])),
      scenario_probs: probabilities(c, horizon),
    };
  });
}

export function beliefsFor(c: Company): Belief[] {
  return HORIZONS.map((horizon) => {
    const challenged = Math.abs(c.lean) >= 0.4 && horizon === 5;
    return {
      horizon,
      issue_date: latestSession(),
      probabilities: probabilities(c, horizon),
      total_weight: round(Math.abs(c.lean) * 1.8 + 0.2),
      no_edge: !hasEdge(c, horizon),
      no_edge_reasons: noEdgeReasons(c, horizon),
      top_evidence: [],
      challenges: challenged
        ? ["Most of the support comes from price signals, which tend to move together."]
        : [],
    };
  });
}
