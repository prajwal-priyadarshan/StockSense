/**
 * All user-facing copy in one module (UI-SPEC §15 enhancement hook 7 and §13's tone rules: no
 * exclamation marks, no apologies beyond "failed on our side", no blaming the user, never
 * "Oops").
 */
import { formatDateIst, formatTimestampIst } from "./lib/format";

const clock = (iso: string) => `${formatTimestampIst(iso).slice(0, 5)} IST`;

export const copy = {
  noSymbolsWatched: "No symbols yet. Add one to see live prices and beliefs.",
  beliefsNotAvailable: "Beliefs are not available yet. They arrive once the forecasting layer is running.",
  noEdgeShort: "no edge",
  marketClosed: (lastCloseIso: string) =>
    `Market closed. Showing the last close from ${formatDateIst(lastCloseIso).slice(0, 6)}, ${clock(lastCloseIso)}.`,
  feedDown: (valuesFromIso: string) =>
    `Live prices are unavailable. Reconnecting. Values are from ${formatTimestampIst(valuesFromIso)}.`,
  noEdge: (widestPct: number, thresholdPct: number, unresolvedHigh: number) =>
    `No edge. The widest scenario is ${widestPct}%, below the ${thresholdPct}% threshold` +
    (unresolvedHigh > 0
      ? `, and ${unresolvedHigh === 1 ? "one" : unresolvedHigh} high-severity challenge${unresolvedHigh === 1 ? " is" : "s are"} unresolved.`
      : "."),
  proposalExpired: (expiredIso: string) =>
    `This proposal expired at ${clock(expiredIso)} and cannot be approved. Expired proposals are never executed later.`,
  chatQuotaExhausted: (resetTime: string) => `You have used all chat turns for today. This resets at ${resetTime}.`,
  tradingDisabled:
    "Trading is off for this workspace. Enabling it needs a connected broker with order permissions, and every order will still need your approval.",
  crossTenant404: "Not found.",
  suspended: (reason: string) => `This workspace is suspended: ${reason}. Your data is safe. Contact support to restore access.`,
  unexpectedError: (requestId: string) => `Something failed on our side. Request ID ${requestId}. Retrying will not duplicate anything.`,
  notComputedYet: "Not computed yet. This arrives once the relevant phase is running.",
  loginFailed: "Could not sign in. Check the password and try again.",
  screenerEmpty: "No screener rows yet. The forecasting layer has not produced beliefs for this horizon.",
  screenerAllNoEdge: (horizon: number, noEdgeCount: number) =>
    `No symbol has an edge at ${horizon}d. ${noEdgeCount} ${noEdgeCount === 1 ? "symbol is" : "symbols are"} marked no edge: ` +
    "the model found no evidence that beats the base rate at this horizon.",
  sampleTooSmall: "n too small",
} as const;
