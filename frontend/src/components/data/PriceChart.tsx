import { useState } from "react";
import { formatDateIst, formatPrice } from "../../lib/format";
import type { DailyClose, Forecast } from "../../types/api";

const H = 240;
/** The drawing's width in its own units. A phone gets a narrower drawing, so that it is scaled
 * down less and the labels stay readable. */
const WIDE = 720;
const NARROW = 360;
const PAD = { top: 12, right: 60, bottom: 24, left: 8 };
/** Sessions of room kept to the right of today for the forecast range. */
const AHEAD = 20;

interface Range {
  horizon: number;
  low: number;
  mid: number | undefined;
  high: number;
}

/** The 80% range of the belief's newest forecast at each horizon. Earlier ones still waiting to
 * mature were issued from other days' prices, so they are left out. */
export function forecastRanges(forecasts: Forecast[]): Range[] {
  const newest = new Map<number, Forecast>();
  for (const f of forecasts) {
    if (f.model !== "belief_v1") continue;
    const held = newest.get(f.horizon);
    if (!held || f.issue_date > held.issue_date) newest.set(f.horizon, f);
  }
  return [...newest.values()]
    .flatMap((f) => {
      const low = f.price_quantiles["0.1"];
      const high = f.price_quantiles["0.9"];
      if (low === undefined || high === undefined) return [];
      return [{ horizon: f.horizon, low, mid: f.price_quantiles["0.5"], high }];
    })
    .sort((a, b) => a.horizon - b.horizon);
}

/** Daily closes, then the range the next 1, 5 and 20 sessions are expected to stay inside. The
 * same numbers are given as text under the chart. */
export function PriceChart({ closes, forecasts }: { closes: DailyClose[]; forecasts: Forecast[] }) {
  const [at, setAt] = useState<number | null>(null);
  const [W] = useState(() => (window.matchMedia?.("(max-width: 560px)").matches ? NARROW : WIDE));
  if (closes.length < 2) return <p className="muted card">Not enough daily prices to draw a chart.</p>;

  const ranges = forecastRanges(forecasts);
  const last = closes.length - 1;
  const values = [...closes.map((c) => c.close), ...ranges.flatMap((r) => [r.low, r.high])];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const steps = last + (ranges.length ? AHEAD : 0);
  const x = (i: number) => PAD.left + (i / steps) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v - min) / span) * (H - PAD.top - PAD.bottom);

  const line = closes.map((c, i) => `${x(i).toFixed(1)},${y(c.close).toFixed(1)}`).join(" ");
  const anchor = `${x(last)},${y(closes[last].close)}`;
  const fan = ranges.length
    ? [
        anchor,
        ...ranges.map((r) => `${x(last + r.horizon)},${y(r.high)}`),
        ...[...ranges].reverse().map((r) => `${x(last + r.horizon)},${y(r.low)}`),
      ].join(" ")
    : "";
  const shown = closes[at ?? last];

  return (
    <figure className="card chart">
      <figcaption className="chart-readout">
        <span className="muted">{formatDateIst(`${shown.day}T15:30:00+05:30`).slice(0, 11)}</span>{" "}
        <span className="numeric">{formatPrice(shown.close)}</span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Daily closing price over ${closes.length} sessions, with the expected range ahead`}
        onMouseLeave={() => setAt(null)}
        onMouseMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const i = Math.round((((e.clientX - box.left) / box.width) * W - PAD.left) / (x(1) - x(0)));
          setAt(Math.max(0, Math.min(last, i)));
        }}
      >
        {[min, (min + max) / 2, max].map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} className="chart-grid" />
            <text x={W - PAD.right + 6} y={y(v) + 4} className="chart-tick">
              {formatPrice(v)}
            </text>
          </g>
        ))}
        {fan && <polygon points={fan} className="chart-band" />}
        <polyline points={line} className="chart-line series-1" />
        {at !== null && <line x1={x(at)} x2={x(at)} y1={PAD.top} y2={H - PAD.bottom} className="chart-cursor" />}
        <circle cx={x(at ?? last)} cy={y(shown.close)} r={4} className="chart-dot series-1" />
        <text x={x(0)} y={H - 6} className="chart-tick">
          {formatDateIst(`${closes[0].day}T15:30:00+05:30`).slice(0, 11)}
        </text>
        <text x={x(last)} y={H - 6} className="chart-tick" textAnchor="middle">
          Today
        </text>
      </svg>
      {ranges.length > 0 && (
        <ul className="plain-list chart-notes muted">
          {ranges.map((r) => (
            <li key={r.horizon}>
              {r.horizon === 1 ? "Next session" : `${r.horizon} sessions`}:{" "}
              <span className="numeric">
                {formatPrice(r.low)} to {formatPrice(r.high)}
              </span>{" "}
              (80% range)
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
