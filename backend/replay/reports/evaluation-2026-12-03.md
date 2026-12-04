# Evaluation: do agents, trust and the Skeptic improve the probabilities?

- Stocks: 50
- Test period: 2026-06-01 to 2026-12-03 (125 trading days); earlier days only warm up the fits
- Lower is better in every score. Brier is summed over the three scenarios.
- Differences are the mean of daily Brier differences; negative favours the row. p is two-sided, Newey-West with lag equal to the horizon.

## 1 session(s) ahead, 6,246 cases

| Forecaster | Brier | RPS | Calibration error | Against volatility baseline | Against the platform |
|---|---:|---:|---:|---:|---:|
| Volatility baseline (ewma_normal) | 0.43494 | 0.11764 | 0.0309 | - | +0.00228 (p=0.48) |
| Base rate alone | 0.43314 | 0.11742 | 0.0228 | -0.00180 (p=0.59) | +0.00048 (p=0.17) |
| Technical agent alone | 0.43253 | 0.11728 | 0.0182 | -0.00241 (p=0.44) | -0.00014 (p=0.53) |
| Quant agent alone | 0.43324 | 0.11744 | 0.0229 | -0.00170 (p=0.61) | +0.00057 (p=0.11) |
| Both agents, equal trust | 0.43266 | 0.11734 | 0.0212 | -0.00227 (p=0.48) | +0.00000 (p=0.73) |
| Both agents, learned trust (the platform) | 0.43266 | 0.11734 | 0.0212 | -0.00228 (p=0.48) | - |
| Learned trust, no Skeptic | 0.43278 | 0.11737 | 0.0218 | -0.00216 (p=0.51) | +0.00011 (p=0.35) |

Reliability of the platform's probabilities:

| Scenario | Said (bin) | Mean said | Happened | Cases |
|---|---|---:|---:|---:|
| derate | 0-10% | 9.4% | 15.9% | 113 |
| derate | 10-20% | 11.6% | 13.1% | 6,133 |
| range | 60-70% | 68.8% | 58.7% | 46 |
| range | 70-80% | 76.1% | 73.0% | 6,198 |
| rerate | 10-20% | 12.4% | 13.9% | 6,241 |

## 5 session(s) ahead, 6,044 cases

| Forecaster | Brier | RPS | Calibration error | Against volatility baseline | Against the platform |
|---|---:|---:|---:|---:|---:|
| Volatility baseline (ewma_normal) | 0.45570 | 0.12440 | 0.0177 | - | -0.00440 (p=0.39) |
| Base rate alone | 0.45942 | 0.12561 | 0.0271 | +0.00370 (p=0.47) | -0.00070 (p=0.17) |
| Technical agent alone | 0.46030 | 0.12592 | 0.0283 | +0.00458 (p=0.37) | +0.00018 (p=0.55) |
| Quant agent alone | 0.46016 | 0.12583 | 0.0255 | +0.00444 (p=0.36) | +0.00004 (p=0.96) |
| Both agents, equal trust | 0.46014 | 0.12592 | 0.0281 | +0.00442 (p=0.38) | +0.00002 (p=0.49) |
| Both agents, learned trust (the platform) | 0.46012 | 0.12591 | 0.0281 | +0.00440 (p=0.39) | - |
| Learned trust, no Skeptic | 0.45994 | 0.12583 | 0.0274 | +0.00422 (p=0.41) | -0.00018 (p=0.58) |

Reliability of the platform's probabilities:

| Scenario | Said (bin) | Mean said | Happened | Cases |
|---|---|---:|---:|---:|
| derate | 0-10% | 7.4% | 16.4% | 292 |
| derate | 10-20% | 12.3% | 13.8% | 5,721 |
| derate | 20-30% | 24.8% | 6.5% | 31 |
| range | 70-80% | 74.9% | 70.9% | 5,965 |
| range | 80-90% | 82.6% | 67.7% | 62 |
| rerate | 0-10% | 5.3% | 22.7% | 150 |
| rerate | 10-20% | 13.0% | 14.9% | 5,847 |
| rerate | 20-30% | 23.6% | 31.7% | 41 |

## 20 session(s) ahead, 5,445 cases

| Forecaster | Brier | RPS | Calibration error | Against volatility baseline | Against the platform |
|---|---:|---:|---:|---:|---:|
| Volatility baseline (ewma_normal) | 0.55139 | 0.15557 | 0.0431 | - | -0.02921 (p=0.02) |
| Base rate alone | 0.57915 | 0.16438 | 0.0923 | +0.02778 (p=0.03) | -0.00143 (p=0.13) |
| Technical agent alone | 0.57990 | 0.16469 | 0.0933 | +0.02853 (p=0.02) | -0.00068 (p=0.17) |
| Quant agent alone | 0.57561 | 0.16315 | 0.0943 | +0.02422 (p=0.03) | -0.00499 (p=0.00) |
| Both agents, equal trust | 0.58062 | 0.16517 | 0.0938 | +0.02925 (p=0.02) | +0.00004 (p=0.49) |
| Both agents, learned trust (the platform) | 0.58059 | 0.16514 | 0.0938 | +0.02921 (p=0.02) | - |
| Learned trust, no Skeptic | 0.58130 | 0.16547 | 0.0944 | +0.02992 (p=0.01) | +0.00071 (p=0.12) |

Reliability of the platform's probabilities:

| Scenario | Said (bin) | Mean said | Happened | Cases |
|---|---|---:|---:|---:|
| derate | 0-10% | 9.3% | 14.0% | 207 |
| derate | 10-20% | 13.2% | 18.2% | 5,148 |
| derate | 20-30% | 23.4% | 11.6% | 69 |
| range | 60-70% | 69.4% | 50.9% | 393 |
| range | 70-80% | 75.9% | 62.1% | 4,911 |
| range | 80-90% | 82.0% | 85.3% | 129 |
| rerate | 0-10% | 8.0% | 17.6% | 769 |
| rerate | 10-20% | 11.7% | 20.7% | 4,676 |
