import { describe, expect, it } from "vitest";
import { copy } from "./copy";

const all: string[] = [
  copy.noSymbols,
  copy.beliefsUnavailable,
  copy.marketClosed("2026-10-06T10:00:00Z"),
  copy.feedDown("2026-10-06T09:42:04Z"),
  copy.noEdge(38, 45, 1),
  copy.chatQuotaExhausted(50),
  copy.tradingDisabled,
  copy.proposalExpired("2026-10-06T09:02:00Z"),
  copy.notFound,
  copy.suspended("unpaid invoice"),
  copy.unexpected("req-1"),
];

describe("copy (UI-SPEC §13)", () => {
  it("reproduces the specified lines", () => {
    expect(copy.marketClosed("2026-10-06T10:00:00Z")).toBe("Market closed. Showing the last close from 06 Oct, 15:30 IST.");
    expect(copy.feedDown("2026-10-06T09:42:04Z")).toBe(
      "Live prices are unavailable. Reconnecting. Values are from 15:12:04 IST.",
    );
    expect(copy.noEdge(38, 45, 1)).toBe(
      "No edge. The widest scenario is 38%, below the 45% threshold, and one high-severity challenge is unresolved.",
    );
    expect(copy.chatQuotaExhausted(50)).toBe("You have used all 50 chat turns for today. This resets at 00:00 IST.");
    expect(copy.proposalExpired("2026-10-06T09:02:00Z")).toBe(
      "This proposal expired at 14:32 IST and cannot be approved. Expired proposals are never executed later.",
    );
    expect(copy.notFound).toBe("Not found.");
    expect(copy.suspended("x")).toBe("This workspace is suspended: x. Your data is safe. Contact support to restore access.");
    expect(copy.unexpected("abc")).toBe(
      "Something failed on our side. Request ID abc. Retrying will not duplicate anything.",
    );
  });
  it("obeys the tone rules", () => {
    for (const line of all) {
      expect(line).not.toContain("!");
      expect(line.toLowerCase()).not.toContain("oops");
      expect(line.toLowerCase()).not.toContain("sorry");
    }
  });
  it("pluralises the unresolved challenges and omits the clause when none", () => {
    expect(copy.noEdge(38, 45, 2)).toContain("2 high-severity challenges are unresolved");
    expect(copy.noEdge(38, 45, 0)).toBe("No edge. The widest scenario is 38%, below the 45% threshold.");
  });
});
