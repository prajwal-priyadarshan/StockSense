import { formatDateIst, formatPercent } from "../../lib/format";
import { copy } from "../../copy";

export interface RegimeValue {
  label: string; // "calm" or "volatile", relative to the history the model was fitted on
  probability: number;
  as_of: string;
  annualised_vol: number;
}

/**
 * `Market calm 91%` - text and a border, no fill (UI-SPEC §7 `RegimeChip`). The regime is
 * market-wide (equal-weighted universe returns), so it sits in the top bar, not on each stock.
 */
export function RegimeChip({ value }: { value: RegimeValue | null | undefined }) {
  if (!value) {
    return (
      <span className="faint" title={copy.notComputedYet}>
        Market {"\u2014"}
      </span>
    );
  }
  const detail =
    `Volatility ${formatPercent(value.annualised_vol)} a year over the last 20 sessions. ` +
    `Calm or volatile is relative to this system's price history, as of ${formatDateIst(`${value.as_of}T15:30:00+05:30`)}`;
  return (
    <span className="pill" title={detail}>
      Market {value.label} <span className="numeric">{formatPercent(value.probability)}</span>
    </span>
  );
}
