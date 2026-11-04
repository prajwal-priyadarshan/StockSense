/**
 * All user-facing copy in one module (UI-SPEC §15 enhancement hook 7 and §13's tone rules: no
 * exclamation marks, no apologies beyond "failed on our side", no blaming the user, never
 * "Oops").
 */
export const copy = {
  noSymbolsWatched: "No symbols yet. Add one to see live prices and beliefs.",
  beliefsNotAvailable: "Beliefs are not available yet. They arrive once the forecasting layer is running.",
  noEdgeShort: "no edge",
  chatQuotaExhausted: (resetTime: string) => `You have used all chat turns for today. This resets at ${resetTime}.`,
  tradingDisabled:
    "Trading is off for this workspace. Enabling it needs a connected broker with order permissions, and every order will still need your approval.",
  crossTenant404: "Not found.",
  suspended: (reason: string) => `This workspace is suspended: ${reason}. Your data is safe. Contact support to restore access.`,
  unexpectedError: (requestId: string) => `Something failed on our side. Request ID ${requestId}. Retrying will not duplicate anything.`,
  notComputedYet: "Not computed yet. This arrives once the relevant phase is running.",
  loginFailed: "Could not sign in. Check the password and try again.",
  screenerEmpty: "No screener rows yet. The forecasting layer has not produced beliefs for this horizon.",
  sampleTooSmall: "n too small",
} as const;
