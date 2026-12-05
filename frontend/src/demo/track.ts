/** Invented alerts and track record for illustration mode. */
import type { AlertItem, CalibrationResponse } from "../types/api";
import type { ReliabilityResponse, TrackRecordResponse } from "../types/generated";
import { COMPANIES, HORIZONS, latestSession, pastSessions, seeded } from "./market";

export function alerts(): AlertItem[] {
  const days = pastSessions(5).reverse();
  const row = (n: number, rule: string, subject: string, severity: string, value: number, causes: unknown, read: boolean) => ({
    alert_id: `demo-alert-${n}`,
    rule_id: rule,
    subject,
    severity,
    value,
    fired_at: `${days[Math.floor(n / 2)]}T${n % 2 ? "05:12:00" : "10:05:00"}Z`,
    causes,
    acknowledged: read,
  });
  return [
    row(0, "derate-watch", "DEMOSTEEL", "critical", 0.424, [], false),
    row(1, "rerate-watch", "DEMOBANK", "warning", 0.43, [], false),
    row(2, "technical-changed", "DEMOTECH", "info", 0, ["agent:technical", "no lean to leans up"], false),
    row(3, "derate-watch", "DEMOENERGY", "warning", 0.37, [], true),
    row(4, "news-changed", "DEMOCHEM", "info", 0, ["agent:news", "no lean to leans down"], true),
    row(5, "rerate-watch", "DEMOPHARMA", "info", 0.295, [], true),
  ];
}

const MODELS: [string, number][] = [
  ["belief_v1", 0],
  ["ewma_normal", 0.0021],
  ["random_walk", 0.0058],
];

export function calibration(): CalibrationResponse {
  const windows = MODELS.flatMap(([model, worse]) =>
    HORIZONS.flatMap((horizon) =>
      [60, 10_000].map((window) => {
        const random = seeded(`${model}:${horizon}:${window}`);
        const near = (target: number) => Number((target + (random() - 0.5) * 0.06 - worse * 4).toFixed(3));
        return {
          model,
          horizon,
          window,
          n: window === 60 ? 720 : 2400 - horizon * 12,
          coverage_50: near(0.51),
          coverage_80: near(0.8),
          coverage_90: near(0.9),
          mean_crps: Number((0.0068 * Math.sqrt(horizon) * (1 + worse * 8)).toFixed(4)),
          mean_brier: Number((0.452 + horizon * 0.0006 + worse + random() * 0.001).toFixed(4)),
        };
      }),
    ),
  );
  const comparisons = ["ewma_normal", "random_walk"].flatMap((baseline, i) =>
    HORIZONS.map((horizon) => {
      const difference = Number((-(i + 1) * 0.0019 + (horizon === 20 ? 0.0027 : 0)).toFixed(4));
      const belief = 0.452 + horizon * 0.0006;
      return {
        baseline,
        horizon,
        window: 10_000,
        n: 2400 - horizon * 12,
        sessions: 200 - horizon,
        belief_brier: belief,
        baseline_brier: Number((belief - difference).toFixed(4)),
        difference,
        sessions_better: Math.round((200 - horizon) * (difference < 0 ? 0.57 : 0.46)),
      };
    }),
  );
  return { resolved_forecasts: 7_104, windows, comparisons };
}

const TRUSTED: [string, number][] = [
  ["technical", 1.12],
  ["quant", 0.94],
  ["news", 0.71],
];

export function trackRecord(): TrackRecordResponse {
  const weeks = pastSessions(60).filter((_, i) => i % 5 === 4);
  const trust = TRUSTED.flatMap(([source, final]) =>
    HORIZONS.flatMap((horizon) => {
      const random = seeded(`${source}:${horizon}:trust`);
      return weeks.map((as_of, i) => {
        const settled = (i + 1) / weeks.length;
        const target = final - (horizon === 20 ? 0.25 : 0);
        return {
          as_of,
          source,
          horizon,
          weight: Number((1 + (target - 1) * settled + (random() - 0.5) * 0.08).toFixed(3)),
          n_resolved: 40 + i * 55,
        };
      });
    }),
  );
  const bins = HORIZONS.flatMap((horizon) =>
    ["rerate", "range", "derate"].flatMap((scenario) => {
      const stated = scenario === "range" ? [0.45, 0.55, 0.65, 0.75] : [0.08, 0.16, 0.26, 0.38];
      const random = seeded(`${scenario}:${horizon}:bins`);
      return stated.map((predicted) => ({
        horizon,
        scenario,
        lower: Math.floor(predicted * 10) / 10,
        n: Math.round(80 + random() * 600),
        predicted,
        observed: Number(Math.max(0, predicted + (random() - 0.5) * 0.08).toFixed(3)),
      }));
    }),
  );
  return { trust, bins };
}

export function reliability(): ReliabilityResponse {
  const latest = trackRecord().trust.filter((t) => t.as_of === pastSessions(60).filter((_, i) => i % 5 === 4).at(-1));
  return {
    as_of: latestSession(),
    sources: latest.map((t) => ({ source: t.source, horizon: t.horizon, weight: t.weight, n_resolved: t.n_resolved })),
    tempering: HORIZONS.map((horizon) => ({
      horizon,
      tau: horizon === 1 ? 0.62 : horizon === 5 ? 0.38 : 0.15,
      n_resolved: COMPANIES.length * (200 - horizon),
    })),
  };
}
