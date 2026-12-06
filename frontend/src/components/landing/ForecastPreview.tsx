import { Reveal } from "./Reveal";

/**
 * An illustration of what a StockSense forecast looks like: a price path that fans out into an
 * 80% range across the four horizons, and a three-way scenario split. The figures are invented
 * and labelled as such; this is a picture of the format, never a live forecast.
 */
const X = { now: 150, d1: 270, d5: 400, d20: 560 };
const MID: Array<[number, number]> = [[X.now, 150], [X.d1, 142], [X.d5, 128], [X.d20, 104]];
const HI: Array<[number, number]> = [[X.now, 150], [X.d1, 128], [X.d5, 98], [X.d20, 52]];
const LO: Array<[number, number]> = [[X.now, 150], [X.d1, 158], [X.d5, 164], [X.d20, 176]];

const line = (pts: Array<[number, number]>) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ");
const band = `${line(HI)} ${[...LO].reverse().map(([x, y]) => `L${x} ${y}`).join(" ")} Z`;

const SCENARIOS = [
  { label: "Re-rate", share: 27, tone: "up" },
  { label: "Range", share: 51, tone: "mid" },
  { label: "De-rate", share: 22, tone: "down" },
] as const;

export function ForecastPreview() {
  return (
    <div className="preview card">
      <div className="preview-head">
        <span className="pill">
          <span className="badge-dot" aria-hidden="true" />
          Illustrative example
        </span>
        <span className="numeric muted">SAMPLE.NS - 20 day horizon</span>
      </div>
      <svg className="preview-chart" viewBox="0 0 640 220" role="img" aria-label="A price path fanning out into an 80 percent range over four horizons">
        <defs>
          <linearGradient id="fan-fill" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--glow-3)" stopOpacity="0.05" />
            <stop offset="100%" stopColor="var(--glow-3)" stopOpacity="0.34" />
          </linearGradient>
          <linearGradient id="fan-line" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--glow-1)" />
            <stop offset="100%" stopColor="var(--glow-3)" />
          </linearGradient>
        </defs>
        {[X.now, X.d1, X.d5, X.d20].map((x, i) => (
          <g key={x}>
            <line x1={x} x2={x} y1="20" y2="188" stroke="var(--border)" strokeDasharray="3 5" />
            <text x={x} y="210" textAnchor="middle" fill="var(--text-faint)" fontSize="11" fontFamily="var(--font-mono)">
              {["Nowcast", "1d", "5d", "20d"][i]}
            </text>
          </g>
        ))}
        <path d="M10 170 C 40 160, 60 178, 90 158 S 125 150, 150 150" stroke="var(--text-muted)" strokeWidth="1.6" fill="none" />
        <path className="fan-band" d={band} fill="url(#fan-fill)" />
        <path className="fan-edge" d={line(HI)} stroke="var(--glow-3)" strokeOpacity="0.55" strokeWidth="1" fill="none" />
        <path className="fan-edge" d={line(LO)} stroke="var(--glow-3)" strokeOpacity="0.55" strokeWidth="1" fill="none" />
        <path className="fan-mid" d={line(MID)} stroke="url(#fan-line)" strokeWidth="2.4" fill="none" strokeLinecap="round" pathLength={1} />
        <circle cx={X.now} cy="150" r="4.5" fill="var(--glow-1)" />
        <circle cx={X.d20} cy="104" r="4.5" fill="var(--glow-3)" />
        <text x={X.d20 - 6} y="40" textAnchor="end" fill="var(--text-muted)" fontSize="11" fontFamily="var(--font-mono)">80% range</text>
      </svg>
      <div className="scenarios" aria-label="Scenario split">
        {SCENARIOS.map((s) => (
          <Reveal key={s.label} className="scenario">
            <div className="scenario-row">
              <span>{s.label}</span>
              <span className="numeric">{s.share}%</span>
            </div>
            <div className="scenario-track">
              <span className={`scenario-fill scenario-fill--${s.tone}`} style={{ width: `${s.share}%` }} />
            </div>
          </Reveal>
        ))}
      </div>
      <p className="fine">Invented numbers, drawn only to show the format. Real forecasts carry the model run and evidence behind them.</p>
    </div>
  );
}
