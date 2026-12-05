import { describe, expect, it } from "vitest";
import { STATS_SCRIPT, startVisitorStats } from "./visitorStats";

describe("visitor statistics", () => {
  it("adds Vercel's script once, however often it is started", () => {
    startVisitorStats();
    startVisitorStats();
    expect(document.querySelectorAll(`script[src="${STATS_SCRIPT}"]`)).toHaveLength(1);
  });
});
