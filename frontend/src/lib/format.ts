/**
 * Display-only formatting (UI-SPEC §10). These functions format numbers the API already
 * computed; none of them derive a new number (§1.9 "the UI never computes").
 */

const INR_NUMBER = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const INR_INT = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export const MISSING = "—"; // em dash, never 0/null/N/A per §10

export function formatPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  return INR_NUMBER.format(value);
}

export function formatChange(change: number | null | undefined, changePct: number | null | undefined): string {
  if (change === null || change === undefined || changePct === null || changePct === undefined) return MISSING;
  const sign = change >= 0 ? "+" : "−";
  const absChange = INR_NUMBER.format(Math.abs(change));
  const absPct = Math.abs(changePct).toFixed(2);
  return `${sign}${absChange} (${sign}${absPct}%)`;
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  const pct = value * 100;
  if (Math.abs(pct) < 1 && pct !== 0) return `${pct.toFixed(1)}%`;
  return `${Math.round(pct)}%`;
}

export function formatQuantity(value: number | null | undefined): string {
  if (value === null || value === undefined) return MISSING;
  return INR_INT.format(value);
}

export function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined) return MISSING;
  // No decimals above ₹1,000 (§10); at or below it the paise are kept.
  if (Math.abs(value) > 1000) return `₹${INR_INT.format(value)}`;
  return `₹${INR_NUMBER.format(value)}`;
}

export function formatReturnRange(low: number | null | undefined, high: number | null | undefined): string {
  if (low === null || low === undefined || high === null || high === undefined) return MISSING;
  const fmt = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%`;
  return `${fmt(low)} … ${fmt(high)}`;
}

/** Relative age with one unit, e.g. "4s", "12m", "3h", "2d" (§10). */
export function formatAge(fromIso: string | null | undefined, nowMs: number = Date.now()): string {
  if (!fromIso) return MISSING;
  const from = Date.parse(fromIso);
  if (Number.isNaN(from)) return MISSING;
  const deltaS = Math.max(0, Math.floor((nowMs - from) / 1000));
  if (deltaS < 60) return `${deltaS}s`;
  const deltaM = Math.floor(deltaS / 60);
  if (deltaM < 60) return `${deltaM}m`;
  const deltaH = Math.floor(deltaM / 60);
  if (deltaH < 24) return `${deltaH}h`;
  const deltaD = Math.floor(deltaH / 24);
  return `${deltaD}d`;
}

const IST_TIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

const IST_DATE = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  year: "numeric",
});

/** `15:12:04 IST` - all timestamps arrive as UTC and are converted for display only (§10). */
export function formatTimestampIst(iso: string | null | undefined): string {
  if (!iso) return MISSING;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return MISSING;
  return `${IST_TIME.format(d)} IST`;
}

/** `06 Oct 2026` (§10). */
export function formatDateIst(iso: string | null | undefined): string {
  if (!iso) return MISSING;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return MISSING;
  return IST_DATE.format(d);
}

/** `coverage 79% (n=142)` style suffix (§10: sample size always shown beside a statistic). */
export function withSampleSize(label: string, n: number): string {
  return `${label} (n=${formatQuantity(n)})`;
}

/** A stored name such as "technical.gap_up" as words, for anything that arrives without a label. */
export function plainWords(name: string): string {
  const words = name.replace(/[._]/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

