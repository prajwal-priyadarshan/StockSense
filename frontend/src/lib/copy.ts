/**
 * Every error and empty message in one place (UI-SPEC §13, §15.7), so tone can be revised and
 * translated without touching components. Each says what happened, why, and what to do. Tone
 * rules: no exclamation marks, no apology beyond "failed on our side", no blame, never "Oops".
 */
import { formatDateIst, formatTimestampIst } from "./format";

const hhmm = (iso: string) => formatTimestampIst(iso).slice(0, 5) + " IST";

export const copy = {
  noSymbols: "No symbols yet. Add one to see live prices and beliefs.",
  beliefsUnavailable: "Beliefs are not available yet. They arrive once the forecasting layer is running.",
  marketClosed: (lastCloseIso: string) =>
    `Market closed. Showing the last close from ${formatDateIst(lastCloseIso).slice(0, 6)}, ${hhmm(lastCloseIso)}.`,
  feedDown: (valuesFromIso: string) =>
    `Live prices are unavailable. Reconnecting. Values are from ${formatTimestampIst(valuesFromIso)}.`,
  noEdge: (widestPct: number, thresholdPct: number, unresolvedHigh: number) =>
    `No edge. The widest scenario is ${widestPct}%, below the ${thresholdPct}% threshold` +
    (unresolvedHigh > 0
      ? `, and ${unresolvedHigh === 1 ? "one" : unresolvedHigh} high-severity challenge${unresolvedHigh === 1 ? " is" : "s are"} unresolved.`
      : "."),
  chatQuotaExhausted: (limit: number) =>
    `You have used all ${limit} chat turns for today. This resets at 00:00 IST.`,
  tradingDisabled:
    "Trading is off for this workspace. Enabling it needs a connected broker with order permissions, and every order will still need your approval.",
  proposalExpired: (expiredIso: string) =>
    `This proposal expired at ${hhmm(expiredIso)} and cannot be approved. Expired proposals are never executed later.`,
  notFound: "Not found.", // nothing more: a cross-tenant 404 must not leak (PRD AC0.3)
  suspended: (reason: string) =>
    `This workspace is suspended: ${reason}. Your data is safe. Contact support to restore access.`,
  unexpected: (requestId: string) =>
    `Something failed on our side. Request ID ${requestId}. Retrying will not duplicate anything.`,
} as const;
