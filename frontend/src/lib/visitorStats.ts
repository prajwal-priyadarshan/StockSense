/**
 * Visitor statistics for the public website: Vercel Web Analytics, which counts page views without
 * cookies and does not name anyone. The script is served by Vercel itself once Analytics is enabled
 * for the project, and it follows navigation between pages on its own.
 *
 * Only `vercel.json` turns this on, so a local run counts nothing and loads nothing.
 */
export const STATS_SCRIPT = "/_vercel/insights/script.js";

type StatsWindow = Window & { va?: (...args: unknown[]) => void; vaq?: unknown[][] };

export function startVisitorStats(target: StatsWindow = window): void {
  if (target.document.querySelector(`script[src="${STATS_SCRIPT}"]`)) return;
  // Holds calls made before the script arrives.
  target.va ??= (...args) => void (target.vaq ??= []).push(args);
  const script = target.document.createElement("script");
  script.defer = true;
  script.src = STATS_SCRIPT;
  target.document.head.appendChild(script);
}
