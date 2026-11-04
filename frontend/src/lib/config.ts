/**
 * Gateway location, following the same convention as `tools/dev-dashboard/app.js`: a single
 * constant, overridable for other environments via a Vite env var. Default matches the gateway's
 * own default bind port (`services/gateway/src/stocksense_gateway/main.py`: `port=8004`).
 */
export const GATEWAY_URL: string =
  import.meta.env.VITE_GATEWAY_URL ?? "http://localhost:8004";
