import { describe, expect, it } from "vitest";
import {
  MISSING,
  formatAge,
  formatChange,
  formatDateIst,
  formatMoney,
  formatPercent,
  formatPrice,
  formatQuantity,
  formatReturnRange,
  formatTimestampIst,
  withSampleSize,
} from "./format";

// One assertion group per row of UI-SPEC §10.
describe("number and time formatting (UI-SPEC §10)", () => {
  it("price: two decimals, Indian grouping", () => {
    expect(formatPrice(146230.5)).toBe("1,46,230.50");
    expect(formatPrice(5)).toBe("5.00");
  });
  it("change: signed, two decimals, percent in parentheses", () => {
    expect(formatChange(-12.4, -0.84)).toBe("−12.40 (−0.84%)");
    expect(formatChange(3, 0.2)).toBe("+3.00 (+0.20%)");
  });
  it("probability: no decimal, except below 1%", () => {
    expect(formatPercent(0.42)).toBe("42%");
    expect(formatPercent(0.004)).toBe("0.4%");
    expect(formatPercent(0)).toBe("0%");
  });
  it("return range: signed one-decimal percents with an ellipsis", () => {
    expect(formatReturnRange(-6.1, 8.4)).toBe("−6.1% … +8.4%");
  });
  it("quantity: integer with grouping", () => {
    expect(formatQuantity(1250)).toBe("1,250");
    expect(formatQuantity(1250000)).toBe("12,50,000");
  });
  it("money: rupee prefix, no decimals above 1,000, decimals kept at or below", () => {
    expect(formatMoney(146230.4)).toBe("₹1,46,230");
    expect(formatMoney(1500.6)).toBe("₹1,501");
    expect(formatMoney(500.5)).toBe("₹500.50");
  });
  it("timestamp is IST 24-hour whatever the browser zone", () => {
    expect(formatTimestampIst("2026-10-06T09:42:04Z")).toBe("15:12:04 IST");
  });
  it("date is 06 Oct 2026", () => {
    expect(formatDateIst("2026-10-06T09:42:04Z")).toBe("06 Oct 2026");
  });
  it("age: one relative unit", () => {
    const now = Date.parse("2026-10-06T12:00:00Z");
    const ago = (s: number) => new Date(now - s * 1000).toISOString();
    expect(formatAge(ago(4), now)).toBe("4s");
    expect(formatAge(ago(12 * 60), now)).toBe("12m");
    expect(formatAge(ago(3 * 3600), now)).toBe("3h");
    expect(formatAge(ago(2 * 86400), now)).toBe("2d");
  });
  it("missing is a dash, never 0, null or N/A", () => {
    for (const out of [
      formatPrice(null),
      formatPrice(undefined),
      formatPrice(Number.NaN),
      formatChange(null, 1),
      formatPercent(undefined),
      formatQuantity(null),
      formatMoney(undefined),
      formatReturnRange(1, null),
      formatAge(null),
      formatTimestampIst(""),
      formatDateIst("not a date"),
    ]) {
      expect(out).toBe(MISSING);
    }
  });
  it("sample size sits beside the statistic", () => {
    expect(withSampleSize("coverage 79%", 142)).toBe("coverage 79% (n=142)");
  });
});
