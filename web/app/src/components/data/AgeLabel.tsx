import { useEffect, useState } from "react";
import { formatAge } from "../../lib/format";

/** `4s`, `2m`, `1h`, turning `--warn` past the staleness threshold for that data type (UI-SPEC §7
 * `AgeLabel`). The threshold comes from the caller (ultimately the API), never computed here. */
export function AgeLabel({
  fromIso,
  staleAfterMs,
}: {
  fromIso: string | null | undefined;
  staleAfterMs?: number;
}) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const ageText = formatAge(fromIso, now);
  const isStale =
    staleAfterMs !== undefined && fromIso !== null && fromIso !== undefined
      ? now - Date.parse(fromIso) > staleAfterMs
      : false;

  return (
    <span className={`numeric ${isStale ? "warn" : "muted"}`}>
      {ageText}
      {isStale && <span className="sr-only"> (stale)</span>}
    </span>
  );
}
