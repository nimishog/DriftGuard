## Detection quality

Family-wise α = 0.05 (Bonferroni: p < 0.0125 per KS feature), PSI alert ≥ 0.25, window = 200 samples.

| Metric | Value |
|---|---|
| False Positive Rate (clean windows) | 2.4% of 250 windows |
| Drift tests per window (6 features) | 6.0 ms mean · 7.6 ms p95 |

| Shift (σ) | Detected | In 1st window | Time-to-detect (windows) | Time-to-detect (samples) |
|---|---|---|---|---|
| 0.2 | 100% | 100% | 1.00 | 200 |
| 0.5 | 100% | 100% | 1.00 | 200 |
| 1.0 | 100% | 100% | 1.00 | 200 |

## Accuracy recovery (concept drift)

| Model | Data | F1 | Accuracy |
|---|---|---|---|
| Champion v1 | pre-drift | 0.937 | 0.942 |
| Champion v1 (stale) | post-drift | 0.608 | 0.470 |
| Challenger (auto-retrained on 200-sample window) | post-drift | 0.950 | 0.945 |

## End-to-end recovery (MTTR)

| Phase | Mean (s) | p50 (s) | p95 (s) |
|---|---|---|---|
| Drift detection | 0.13 | 0.12 | 0.15 |
| Lock + Docker spawn | 2.14 | 2.17 | 2.24 |
| Retrain + validate | 0.16 | 0.17 | 0.17 |
| Hot-swap live | 0.05 | 0.05 | 0.06 |
| **Total MTTR** | 2.48 | 2.52 | 2.59 |

_10 live runs against the docker-compose stack (CPU only)._
