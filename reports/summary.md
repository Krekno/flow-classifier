# Run summary

Generated from `runs/*/metrics.json`. The headline model is `rf_time`;
`rf_day` is the cross-day stress test and `lodo_*` are leave-one-dataset-out.

| Run | Test rows | Attacks | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rf_time | 542,418 | 49,123 | 0.464 | 0.869 | 0.933 | 0.900 | 1.40% | 0.9970 | 0.9673 |
| rf_day | 1,031,710 | 147,145 | 0.336 | 0.718 | 0.994 | 0.834 | 6.49% | 0.9654 | 0.7541 |
| lodo_cic-unsw-nb15_to_cic-ids-2017 | 346,315 | 98,635 | 0.385 | 0.000 | 0.000 | 0.000 | 2.02% | 0.4920 | 0.3205 |
| lodo_cic-ids-2017_to_cic-unsw-nb15 | 685,395 | 48,510 | 0.500 | 0.047 | 0.413 | 0.085 | 63.34% | 0.3997 | 0.0606 |

## Domain-shift diagnostics

- Adversarial validation: dataset-origin ROC-AUC 1.0000, accuracy 0.9999 on 200,000 flows.
- Logistic LODO for cic-ids-2017: AUC 0.507 +/- 0.123 (range 0.349-0.655) over 5 source samples.
- Logistic LODO for cic-unsw-nb15: AUC 0.593 +/- 0.028 (range 0.546-0.619) over 5 source samples.

