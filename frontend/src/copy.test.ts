import { describe, expect, it } from "vitest";
import { copy } from "./copy";

const lines: string[] = [
  copy.noSymbolsWatched,
  copy.beliefsNotAvailable,
  copy.marketClosed("2026-10-06T10:00:00Z"),
  copy.feedDown("2026-10-06T09:42:04Z"),
  copy.noEdge(38, 45, 1),
  copy.chatQuotaExhausted("00:00 IST"),
  copy.tradingDisabled,
  copy.proposalExpired("2026-10-06T09:02:00Z"),
  copy.crossTenant404,
  copy.suspended("unpaid invoice"),
  copy.unexpectedError("req-1"),
  copy.loginFailed,
  copy.screenerEmpty,
  copy.screenerAllNoEdge(5, 50),
];

describe("copy (UI-SPEC §13)", () => {
  it("reproduces the specified time-bearing lines", () => {
    expect(copy.marketClosed("2026-10-06T10:00:00Z")).toBe("Market closed. Showing the last close from 06 Oct, 15:30 IST.");
    expect(copy.feedDown("2026-10-06T09:42:04Z")).toBe(
      "Live prices are unavailable. Reconnecting. Values are from 15:12:04 IST.",
    );
    expect(copy.noEdge(38, 45, 1)).toBe(
      "No edge. The widest scenario is 38%, below the 45% threshold, and one high-severity challenge is unresolved.",
    );
    expect(copy.proposalExpired("2026-10-06T09:02:00Z")).toBe(
      "This proposal expired at 14:32 IST and cannot be approved. Expired proposals are never executed later.",
    );
  });
  it("pluralises, and drops the challenge clause when none are open", () => {
    expect(copy.noEdge(38, 45, 2)).toContain("2 high-severity challenges are unresolved");
    expect(copy.noEdge(38, 45, 0)).toBe("No edge. The widest scenario is 38%, below the 45% threshold.");
  });
  it("says why the screener is empty when beliefs exist but none has an edge", () => {
    expect(copy.screenerAllNoEdge(5, 50)).toBe(
      "No symbol has an edge at 5d. 50 symbols are marked no edge: the model found no evidence that beats the base rate at this horizon.",
    );
    expect(copy.screenerAllNoEdge(1, 1)).toContain("1 symbol is marked no edge");
  });
  it("a cross-tenant 404 says nothing more", () => {
    expect(copy.crossTenant404).toBe("Not found.");
  });
  it("obeys the tone rules", () => {
    for (const line of lines) {
      expect(line).not.toContain("!");
      expect(line.toLowerCase()).not.toMatch(/oops|sorry/);
    }
  });
});
