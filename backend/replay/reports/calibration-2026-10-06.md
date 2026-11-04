# StockSense calibration report (daily, walk-forward)

- Symbols: 50
- Daily bars: 2025-09-28 to 2026-10-04
- Minimum history before the first issue date: 100 sessions
- Outcome: h-session log return from the close at the issue date.
- Intervals: nominal 50%, 80% and 90% from the quantile levels shown in the model.

## Horizon 1 session(s)

| Model | Issued | Cov 50% | Cov 80% | Cov 90% | Mean CRPS | Mean width 80% |
|---|---:|---:|---:|---:|---:|---:|
| random_walk | 7500 | 0.452 | 0.751 | 0.859 | 0.007760 | 0.035296 |
| ewma_normal | 7500 | 0.558 | 0.817 | 0.893 | 0.007637 | 0.042877 |
| garch_normal | 7500 | 0.570 | 0.822 | 0.895 | 0.007696 | 0.043786 |
| gbm_quantile_v1 | 7500 | 0.489 | 0.781 | 0.876 | 0.007777 | 0.038169 |

Champion (best baseline by CRPS): **ewma_normal**.
Promotion gate for `gbm_quantile_v1`: **keep champion**.
- blocked: CRPS 0.007777 worse than champion 0.007637

## Horizon 5 session(s)

| Model | Issued | Cov 50% | Cov 80% | Cov 90% | Mean CRPS | Mean width 80% |
|---|---:|---:|---:|---:|---:|---:|
| random_walk | 7300 | 0.452 | 0.754 | 0.858 | 0.017217 | 0.082346 |
| ewma_normal | 7300 | 0.543 | 0.819 | 0.898 | 0.016582 | 0.096211 |
| garch_normal | 7300 | 0.558 | 0.827 | 0.906 | 0.016715 | 0.099270 |
| gbm_quantile_v1 | 7300 | 0.473 | 0.768 | 0.870 | 0.017085 | 0.086163 |

Champion (best baseline by CRPS): **ewma_normal**.
Promotion gate for `gbm_quantile_v1`: **keep champion**.
- blocked: CRPS 0.017085 worse than champion 0.016582

## Horizon 20 session(s)

| Model | Issued | Cov 50% | Cov 80% | Cov 90% | Mean CRPS | Mean width 80% |
|---|---:|---:|---:|---:|---:|---:|
| random_walk | 6550 | 0.448 | 0.735 | 0.822 | 0.036792 | 0.174178 |
| ewma_normal | 6550 | 0.528 | 0.825 | 0.912 | 0.033024 | 0.196403 |
| garch_normal | 6550 | 0.549 | 0.845 | 0.926 | 0.033212 | 0.205838 |
| gbm_quantile_v1 | 6550 | 0.470 | 0.771 | 0.857 | 0.035896 | 0.179717 |

Champion (best baseline by CRPS): **ewma_normal**.
Promotion gate for `gbm_quantile_v1`: **keep champion**.
- blocked: CRPS 0.035896 worse than champion 0.033024
