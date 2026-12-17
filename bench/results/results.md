## Detection quality

Family-wise α = 0.05 (Bonferroni: p < 0.0125 per KS feature), PSI alert ≥ 0.25, window = 200 samples.

| Metric | Value |
|---|---|
| False Positive Rate (clean windows) | 4.0% (95% CI 3.3–4.8%) of 2500 windows, 100 seeds |
| Drift tests per window (6 features) | 5.7 ms mean · 7.4 ms p95 |

| Shift (σ) | Detected (95% CI) | In 1st window (95% CI) | Time-to-detect (windows) | Time-to-detect (samples) |
|---|---|---|---|---|
| 0.2 | 100% (96–100%) | 82% (73–88%) | 1.22 | 244 |
| 0.5 | 100% (96–100%) | 100% (96–100%) | 1.00 | 200 |
| 1.0 | 100% (96–100%) | 100% (96–100%) | 1.00 | 200 |

## Accuracy recovery (concept drift)

Mean over 100 seeds, 95% CI in brackets.

| Model | Data | F1 | Accuracy |
|---|---|---|---|
| Champion v1 | pre-drift | 0.937 | 0.942 [0.941, 0.943] |
| Champion v1 (stale) | post-drift | 0.608 [0.606, 0.610] | 0.471 [0.468, 0.473] |
| Challenger (auto-retrained on 200-sample window) | post-drift | 0.945 [0.943, 0.947] | 0.939 [0.937, 0.941] |

## End-to-end recovery (MTTR)

| Phase | Mean (s) | p50 (s) | p95 (s) |
|---|---|---|---|
| Drift detection | 0.07 | 0.06 | 0.12 |
| Lock + Docker spawn | 1.83 | 1.76 | 2.18 |
| Retrain + validate | 0.16 | 0.16 | 0.25 |
| Hot-swap live | 0.08 | 0.06 | 0.13 |
| **Total MTTR** | 2.15 | 2.09 | 2.57 |

_10 live runs against the docker-compose stack (CPU only)._

## Retraining strategies: synthetic regime-shift stream

20 seeds × 65 windows of 200; mean prequential accuracy, 95% CI.

| Strategy | Accuracy (95% CI) | Training runs | Promoted |
|---|---|---|---|
| Static model (never retrain) | 0.763 [0.762, 0.765] | 0 | 0 |
| Scheduled (every 10 windows) | 0.821 [0.820, 0.822] | 6 | 6 |
| Retrain every window | 0.923 [0.922, 0.924] | 65 | 65 |
| **DriftGuard** (drift-triggered + gate) | 0.917 [0.915, 0.918] | 6.85 | 3.1 |

## Retraining strategies: ELEC2 (real electricity-price data)

216 chronological windows of 200 after a 2000-row warm-up; 95% CI by moving-block bootstrap. *Persistence* predicts the previous label: a strong ELEC2 baseline driven by label autocorrelation, which feature-based models don't use.

| Strategy | Accuracy (95% CI) | Training runs | Promoted |
|---|---|---|---|
| Persistence (previous label) | 0.853 [0.845, 0.862] | 0 | 0 |
| Static model (never retrain) | 0.673 [0.647, 0.697] | 0 | 0 |
| Scheduled (every 10 windows) | 0.751 [0.709, 0.786] | 21 | 21 |
| Retrain every window | 0.773 [0.747, 0.793] | 216 | 216 |
| **DriftGuard** (drift-triggered + gate) | 0.770 [0.744, 0.792] | 108 | 94 |
| **DriftGuard**, 4-window cooldown | 0.758 [0.732, 0.779] | 44 | 40 |
