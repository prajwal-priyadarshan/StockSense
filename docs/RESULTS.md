# Results

**Question.** Does a team of specialised agents, combined with track-record trust and a Skeptic, give better calibrated
stock-movement probabilities than a single agent or a simple volatility baseline?

**Answer from this data: no.** At 1 and 5 sessions no version differs significantly from the volatility baseline. At 20
sessions every version built on the belief engine is significantly *worse* than the baseline. Learned trust and the
Skeptic made no significant difference.

Only the two price-based agents (technical and quant) could be tested. The news, fundamental, flow and regime agents do
not move probabilities, so **this is not yet a test of the full team**.

## Method

- 50 stocks (today's Nifty 50), horizons of 1, 5 and 20 sessions.
- Test period 1 June 2026 to 3 December 2026, 125 trading days. Earlier days only warm up the fits.
- Every version is replayed walk forward: ratios, trust and tempering use only outcomes known by each day.
- Every version is scored on the same cases, against the outcome the ledger resolved for the baseline forecast.
- Scores: Brier (summed over three scenarios), ranked probability score, calibration error. Lower is better.
- Differences are tested on daily mean Brier differences with a Newey-West variance, lag equal to the horizon.

Reproduce with:

```bash
backend/scripts/run_evaluation
```

The full report, with reliability tables, is
[`../backend/replay/reports/evaluation-2026-12-03.md`](../backend/replay/reports/evaluation-2026-12-03.md).

## Brier score

| Forecaster | 1 session | 5 sessions | 20 sessions |
|---|---:|---:|---:|
| Volatility baseline (`ewma_normal`) | 0.4349 | **0.4557** | **0.5514** |
| Base rate alone | 0.4331 | 0.4594 | 0.5792 |
| Technical agent alone | **0.4325** | 0.4603 | 0.5799 |
| Quant agent alone | 0.4332 | 0.4602 | 0.5756 |
| Both, equal trust | 0.4327 | 0.4601 | 0.5806 |
| Both, learned trust (the platform) | 0.4327 | 0.4601 | 0.5806 |
| Learned trust, no Skeptic | 0.4328 | 0.4599 | 0.5813 |
| Cases | 6,246 | 6,044 | 5,445 |

## The platform against the volatility baseline

| Horizon | Brier difference (platform minus baseline) | p |
|---|---:|---:|
| 1 session | -0.0023 | 0.48 |
| 5 sessions | +0.0044 | 0.39 |
| 20 sessions | +0.0292 | 0.02 |

## Reading the numbers

- **The platform is close to the base rate.** It differs from "base rate alone" by less than 0.0015 at every horizon,
  none significantly. The evidence moves probabilities very little, and rightly: it has shown little value.
- **At 20 sessions the baseline wins** because it widens and narrows with volatility, while a base rate does not. The
  platform stated about 76% for range-bound where it happened 62% of the time. Anchoring the belief on the volatility
  model's own scenario probabilities instead of the base rate is the obvious next experiment.
- **Learned trust equals equal trust.** Fitted weights stayed near 1, so there was nothing for them to change.
- **The Skeptic is neutral.** Removing it moved scores by about 0.001 or less, not significantly.
- **Quant alone beats the platform at 20 sessions** (by 0.005), yet is still well behind the baseline.

## What limits these results

- **The test period is not untouched.** It was fixed before this evaluation ran, but earlier calibration work on this
  project had already looked at the same history, and some rules were designed after that.
- **Many comparisons.** Eighteen differences are tested; one or two "significant" ones could arise by chance. The
  20-session gap against the baseline is the one that appears in every version.
- **Overlap.** 125 days hold only about six separate 20-session windows, so p-values at that horizon are likely too
  small.
- **One market episode.** Six months, one country, 50 large companies.
- **Survivorship.** Today's index members are applied to the past.
- **Corporate actions.** Sessions around unadjusted price jumps are left out of ratio fitting, but cases that straddle
  one are still scored, for every version alike.
- **Regime check.** The evaluation applies it to every test day; the live system applies it from 5 December 2026.
- **No documents.** With no news, results or deals, nothing here says whether they would help. When news is collected,
  its value should also be scored on documents published after the extraction model's training cutoff.

## What this supports saying

The platform's contribution is **traceability and honesty**, not predictive gain: every number can be followed to a
source, "no edge" is said when there is none, and a negative result can be measured and reported. Claims of better
prediction are not supported.
