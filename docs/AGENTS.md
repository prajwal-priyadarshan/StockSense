# The agents

Every analyst obeys one contract (`backend/packages/agents/src/stocksense_agents/base.py`), checked for all of them in
the contract tests: it reads only what was known by the day asked about, names a source for every piece of evidence,
gives the same report for the same inputs, and says `no_data` or `failed` rather than guessing.

"Moves beliefs" means likelihood ratios are fitted for its evidence. Accuracy figures are from
[`RESULTS.md`](RESULTS.md): mean Brier score over June to December 2026, lower is better, with the volatility baseline
beside it.

---

## Technical Analyst

**Looks at:** daily price trend, breakouts, gaps and volume. No language model. **Moves beliefs:** yes.

**Inputs:** daily bars up to the day.

**Evidence keys:** `technical.breakout_20d`, `technical.breakdown_20d`, `technical.cross_up`, `technical.cross_down`,
`technical.volume_spike`, `technical.gap_up`, `technical.gap_down`, each `:weak` or `:strong`. The intraday service
also emits `technical.intraday_*` keys; no ratios are fitted for them, so they change nothing yet.

**Failure modes:** needs a long price history before it reports; an unadjusted split or bonus looks like a crash
(sessions around such jumps are left out of ratio fitting and the belief says so).

| Agent alone | 1 session | 5 sessions | 20 sessions |
|---|---:|---:|---:|
| Technical | 0.4325 | 0.4603 | 0.5799 |
| Volatility baseline | 0.4349 | 0.4557 | 0.5514 |

No difference in its favour is statistically significant; at 20 sessions it is significantly worse than the baseline.

## Quant Analyst

**Looks at:** volatility and the likely price range. No language model. Takes no side, so its stance is always neutral.
**Moves beliefs:** yes.

**Inputs:** daily bars.

**Evidence keys:** `quant.vol_regime_high`, `quant.vol_regime_low`.

**Failure modes:** a sudden event widens real outcomes before the volatility estimate catches up.

| Agent alone | 1 session | 5 sessions | 20 sessions |
|---|---:|---:|---:|
| Quant | 0.4332 | 0.4602 | 0.5756 |
| Volatility baseline | 0.4349 | 0.4557 | 0.5514 |

## Regime Analyst

**Looks at:** whether the market as a whole is calm or volatile (a two-state hidden Markov model).
**Moves beliefs:** no. The market changes regime only a few times in the stored history and each change hits every
stock at once, so a fitted ratio would rest on a handful of independent cases. The Skeptic does use the regime, to cut
signals that have not worked in one like today's.

**Evidence keys:** `regime.market_calm`, `regime.market_volatile`.

**Failure modes:** "calm" and "volatile" are relative to the stored history. **Accuracy:** not measured.

## News & Filings Analyst

**Looks at:** company announcements and news. A language model extracts events; each must be backed by words quoted
from the document, and an extraction whose quote is not in the document is rejected. **Moves beliefs:** no.

**Inputs:** documents collected from the feeds in `NEWS_FEEDS`.

**Evidence keys:** `event.<type>.<direction>` where type is one of earnings, guidance, order_win, regulatory_action,
management_change, pledge_change, m_and_a, rating_change, litigation, other.

**Failure modes:** no feed configured (the present state), feeds not read for more than three days, one story retold by
several outlets (counted once), and a model that has already seen what followed an old announcement.

**Accuracy:** extraction precision 0.96 on 31 synthetic documents; **not measured on real documents**, and its effect
on probabilities is not measured at all.

## Fundamental Analyst

**Looks at:** the latest quarterly results against the same quarter a year earlier. All arithmetic is code.
**Moves beliefs:** no.

**Inputs:** results files imported with `backend/scripts/import_market_data results` ([`DATA-SOURCES.md`](DATA-SOURCES.md)).

**Evidence keys:** `fundamental.<revenue_growth|profit_growth|eps_growth|margin>.<up|down>`.

**Failure modes:** nothing imported (the present state); results older than 135 days; no comparable year-earlier
quarter; per-share figures are ignored when the share count appears to have changed.

**Accuracy:** not measured.

## Flow Analyst

**Looks at:** net buying or selling in bulk and block deals against usual volume; institutional money across the market
as background. **Moves beliefs:** no.

**Inputs:** deal and institutional files imported with `import_market_data`.

**Evidence keys:** `flow.deals.buying`, `flow.deals.selling`.

**Failure modes:** nothing imported (the present state); files not up to date; the expected column headings have not
been checked against a real exchange download.

**Accuracy:** not measured.

---

## The agents that are not analysts

| Agent | Role | Notes |
|---|---|---|
| Conductor | Routes chat questions | Rules first; a model only picks a kind from a fixed list; asks when unsure |
| Skeptic | Challenges evidence | See [`ARCHITECTURE.md`](ARCHITECTURE.md) section 4; its removal changed no score significantly |
| Narrator | Phrases facts | Numbers and citations checked; template fallback |
| Auditor | Scores forecasts, fits trust | Trust is per agent and horizon; to date it has stayed close to 1 |
| Sentinel | Alerts | On a belief crossing a level, or an agent changing its view |
