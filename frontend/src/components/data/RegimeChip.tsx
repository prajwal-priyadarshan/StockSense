import { formatPercent } from "../../lib/format";
import { copy } from "../../copy";

export interface RegimeValue {
  label: "Calm" | "Trending" | "Stressed";
  probability: number;
}

/**
 * `Calm 0.72` - text and a border, no fill (UI-SPEC §7 `RegimeChip`).
 *
 * The gateway does not expose a regime field on any response yet (checked `QuoteModel`,
 * `ScreenerItem`, `StockPageResponse` in `packages/schemas/src/stocksense_schemas/api_models.py` -
 * `packages/quant/src/stocksense_quant/regime.py`'s HMM regime model is not wired to any REST
 * endpoint). Per §8 "Not computed yet", this renders the placeholder with a tooltip rather than
 * inventing a regime.
 */
export function RegimeChip({ value }: { value: RegimeValue | null | undefined }) {
  if (!value) {
    return (
      <span className="faint" title={copy.notComputedYet}>
        {"—"}
      </span>
    );
  }
  return (
    <span
      style={{
        display: "inline-block",
        padding: "1px var(--s-3)",
        border: "var(--border-w) solid var(--border-strong)",
        borderRadius: "var(--radius-pill)",
        fontSize: "var(--fs-sm)",
      }}
    >
      {value.label} <span className="numeric">{formatPercent(value.probability)}</span>
    </span>
  );
}
