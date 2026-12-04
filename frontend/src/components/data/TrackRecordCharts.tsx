import { agentTitle } from "../agents/labels";
import type { ReliabilityBinModel, TrustPoint } from "../../types/generated";

const W = 320;
const H = 180;
const PAD = { top: 12, right: 12, bottom: 26, left: 34 };
const plotW = W - PAD.left - PAD.right;
const plotH = H - PAD.top - PAD.bottom;
const MAX_WEIGHT = 1.5;
const SCENARIOS = [
  { key: "rerate", title: "Re-rating" },
  { key: "range", title: "Range-bound" },
  { key: "derate", title: "De-rating" },
];

function Axes({ ticks, top, xLabel }: { ticks: string[]; top: number; xLabel: [string, string] }) {
  return (
    <>
      {ticks.map((label, i) => {
        const y = PAD.top + plotH - (i / (ticks.length - 1)) * plotH;
        return (
          <g key={label}>
            <line x1={PAD.left} x2={PAD.left + plotW} y1={y} y2={y} className="chart-grid" />
            <text x={PAD.left - 6} y={y + 4} textAnchor="end" className="chart-tick">
              {label}
            </text>
          </g>
        );
      })}
      <text x={PAD.left} y={H - 8} className="chart-tick">
        {xLabel[0]}
      </text>
      <text x={PAD.left + plotW} y={H - 8} textAnchor="end" className="chart-tick" data-top={top}>
        {xLabel[1]}
      </text>
    </>
  );
}

/** Each source's trust weight over time, one small chart per horizon on a shared scale. */
export function TrustChart({ trust }: { trust: TrustPoint[] }) {
  if (trust.length === 0) return <p className="muted card">No trust weights have been fitted yet.</p>;
  const horizons = [...new Set(trust.map((t) => t.horizon))].sort((a, b) => a - b);
  const sources = [...new Set(trust.map((t) => t.source))].sort();
  const days = [...new Set(trust.map((t) => t.as_of))].sort();
  const x = (day: string) => PAD.left + (days.length > 1 ? (days.indexOf(day) / (days.length - 1)) * plotW : plotW);
  const y = (w: number) => PAD.top + plotH - (Math.min(w, MAX_WEIGHT) / MAX_WEIGHT) * plotH;
  return (
    <>
      <ul className="chart-legend">
        {sources.map((s, i) => (
          <li key={s}>
            <span className={`swatch series-${i + 1}`} aria-hidden="true" />
            {agentTitle(s)}
          </li>
        ))}
      </ul>
      <div className="chart-row">
        {horizons.map((h) => (
          <figure key={h} className="card chart">
            <figcaption>{h === 1 ? "1 session ahead" : `${h} sessions ahead`}</figcaption>
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Trust weights over time, ${h} sessions ahead`}>
              <Axes ticks={["0", "0.5", "1.0", "1.5"]} top={MAX_WEIGHT} xLabel={[days[0], days[days.length - 1]]} />
              {sources.map((s, i) => {
                const mine = trust.filter((t) => t.source === s && t.horizon === h);
                const end = mine[mine.length - 1];
                return (
                  <g key={s}>
                    <polyline
                      points={mine.map((t) => `${x(t.as_of)},${y(t.weight)}`).join(" ")}
                      className={`chart-line series-${i + 1}`}
                    />
                    {end && (
                      <circle cx={x(end.as_of)} cy={y(end.weight)} r={4} className={`chart-dot series-${i + 1}`}>
                        <title>{`${agentTitle(s)}: ${end.weight.toFixed(2)} on ${end.as_of}, from ${end.n_resolved} resolved`}</title>
                      </circle>
                    )}
                  </g>
                );
              })}
            </svg>
            <p className="faint note">
              {sources
                .map((s) => {
                  const mine = trust.filter((t) => t.source === s && t.horizon === h);
                  return mine.length ? `${agentTitle(s)} ${mine[mine.length - 1].weight.toFixed(2)}` : null;
                })
                .filter(Boolean)
                .join(", ")}
            </p>
          </figure>
        ))}
      </div>
    </>
  );
}

/** What the beliefs said against how often it happened: on the diagonal, the two agree. Bins with
 * fewer than `minimum` cases are left out rather than drawn as if they meant something. */
export function ReliabilityDiagram({ bins, horizon, minimum }: { bins: ReliabilityBinModel[]; horizon: number; minimum: number }) {
  const usable = bins.filter((b) => b.horizon === horizon && b.n >= minimum);
  if (usable.length === 0) return <p className="muted card">Too few resolved beliefs at this horizon to draw.</p>;
  const x = (p: number) => PAD.left + p * plotW;
  const y = (p: number) => PAD.top + plotH - p * plotH;
  return (
    <>
      <div className="chart-row">
        {SCENARIOS.map((s) => {
          const mine = usable.filter((b) => b.scenario === s.key);
          return (
            <figure key={s.key} className="card chart">
              <figcaption>{s.title}</figcaption>
              <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${s.title}: stated chance against how often it happened`}>
                <Axes ticks={["0%", "50%", "100%"]} top={1} xLabel={["said 0%", "said 100%"]} />
                <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} className="chart-diagonal" />
                <polyline points={mine.map((b) => `${x(b.predicted)},${y(b.observed)}`).join(" ")} className="chart-line series-1" />
                {mine.map((b) => (
                  <circle key={b.lower} cx={x(b.predicted)} cy={y(b.observed)} r={4} className="chart-dot series-1">
                    <title>{`Said ${(b.predicted * 100).toFixed(0)}%, happened ${(b.observed * 100).toFixed(0)}% of ${b.n}`}</title>
                  </circle>
                ))}
              </svg>
            </figure>
          );
        })}
      </div>
      <details>
        <summary>The same figures as a table</summary>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Scenario</th>
                <th scope="col" className="numeric">Said</th>
                <th scope="col" className="numeric">Happened</th>
                <th scope="col" className="numeric">Cases</th>
              </tr>
            </thead>
            <tbody>
              {usable.map((b) => (
                <tr key={`${b.scenario}-${b.lower}`}>
                  <td>{SCENARIOS.find((s) => s.key === b.scenario)?.title ?? b.scenario}</td>
                  <td className="numeric">{(b.predicted * 100).toFixed(0)}%</td>
                  <td className="numeric">{(b.observed * 100).toFixed(0)}%</td>
                  <td className="numeric">{b.n.toLocaleString("en-IN")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
