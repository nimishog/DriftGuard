## Detection quality

Family-wise α = 0.05 (Bonferroni: p < 0.0125 per KS feature), PSI alert ≥ 0.25, window = 200 samples.

| Metric | Value |
|---|---|
| False Positive Rate (clean windows) | 2.4% of 250 windows |
| Drift tests per window (6 features) | 5.8 ms mean · 7.8 ms p95 |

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
| Drift detection | 0.11 | 0.11 | 0.13 |
| Lock + Docker spawn | 2.68 | 2.67 | 2.75 |
| Retrain + validate | 0.26 | 0.25 | 0.37 |
| Hot-swap live | 0.06 | 0.05 | 0.09 |
| **Total MTTR** | 3.11 | 3.08 | 3.26 |

_10 live runs against the docker-compose stack (CPU only)._
