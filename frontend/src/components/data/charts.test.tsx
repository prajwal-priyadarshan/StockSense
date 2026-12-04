import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PriceChart, forecastRanges } from "./PriceChart";
import { ReliabilityDiagram, TrustChart } from "./TrackRecordCharts";
import type { Forecast } from "../../types/api";

const forecast = (horizon: number, model = "belief_v1", issue_date = "2026-12-04") =>
  ({ horizon, model, issue_date, price_quantiles: { "0.1": 95, "0.5": 100, "0.9": 105 } }) as unknown as Forecast;

describe("PriceChart", () => {
  it("draws only the belief's ranges and says them in words", () => {
    expect(forecastRanges([forecast(5), forecast(1), forecast(1, "ewma_normal")]).map((r) => r.horizon)).toEqual([1, 5]);
    render(
      <PriceChart
        closes={[
          { day: "2026-12-03", close: 99 },
          { day: "2026-12-04", close: 100 },
        ]}
        forecasts={[forecast(1)]}
      />,
    );
    expect(screen.getByText(/Next session/)).toBeInTheDocument();
  });

  it("keeps only the newest forecast of each horizon", () => {
    const old = { ...forecast(5, "belief_v1", "2026-11-30"), price_quantiles: { "0.1": 1, "0.9": 2 } };
    expect(forecastRanges([old, forecast(5)])).toEqual([{ horizon: 5, low: 95, mid: 100, high: 105 }]);
  });

  it("says when there is too little to draw", () => {
    render(<PriceChart closes={[]} forecasts={[]} />);
    expect(screen.getByText(/Not enough daily prices/)).toBeInTheDocument();
  });
});

describe("track record charts", () => {
  it("names each source and its latest weight", () => {
    render(<TrustChart trust={[{ as_of: "2026-12-04", source: "technical", horizon: 1, weight: 1.01, n_resolved: 10 }]} />);
    expect(screen.getByText("Technical Analyst 1.01")).toBeInTheDocument();
  });

  it("leaves out bins with too few cases", () => {
    const bin = { horizon: 5, scenario: "range", lower: 0.7, n: 3, predicted: 0.72, observed: 1 };
    render(<ReliabilityDiagram bins={[bin]} horizon={5} minimum={30} />);
    expect(screen.getByText(/Too few resolved beliefs/)).toBeInTheDocument();
  });
});
