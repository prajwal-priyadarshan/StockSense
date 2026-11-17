# StockSense slippage-versus-quotes report

Simulated 1-lot buy/sell fills against 23000 (symbol, day) samples across 50 symbols, compared with the realised next-session high-low range from the same historical daily bars. Not a claim the simulated price is correct - a sanity check that the slippage model's assumed cost is the right order of magnitude.

| Metric | Simulated slippage (bps) | Next-session range (bps) |
|---|---:|---:|
| Mean | 5.00 | 214.07 |
| Median (p50) | 5.00 | 188.73 |
| p90 | 5.23 | 349.96 |

The model's median assumed slippage (5.00 bps) is **smaller** than the median realised next-session range (188.73 bps) - plausible, since slippage should ordinarily be a fraction of a session's full trading range.
