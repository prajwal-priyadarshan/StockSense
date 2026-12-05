/**
 * Illustration mode: the web app shows made-up sample data and sends nothing to a gateway. It is
 * all or nothing, so real and invented figures never share a screen.
 *
 * On when the build sets `VITE_DEMO_DATA=true` (the public website, which has no backend), or for
 * one browser tab after opening any page with `?demo=1`. `?demo=0` leaves it.
 */
const KEY = "stocksense.demo";

export function detectDemoMode(flag: string | undefined, search: string, store: Pick<Storage, "getItem" | "setItem">): boolean {
  const asked = new URLSearchParams(search).get("demo");
  if (asked === "1" || asked === "0") store.setItem(KEY, asked);
  const held = store.getItem(KEY);
  if (held === "1") return true;
  if (held === "0") return false;
  return flag === "true";
}

export const DEMO_MODE: boolean =
  typeof window !== "undefined" &&
  detectDemoMode(import.meta.env.VITE_DEMO_DATA, window.location.search, window.sessionStorage);
