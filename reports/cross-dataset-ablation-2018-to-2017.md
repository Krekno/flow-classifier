# Cross-dataset feature ablation: CSE-CIC-IDS2018 → CIC-IDS2017

Train on CSE-CIC-IDS2018, calibrate and select the threshold on a held-out
2018 split, evaluate on CIC-IDS2017. Only source-selected correlated
feature subsets are reported. They are ranked by absolute rank-biserial
correlation with the label on the source training rows only. Target labels
are used for evaluation only; the `target_fpr_1pct` figure is an oracle
upper bound.

## Protocol

| Item | Value |
|---|---|
| Source dataset | cic-ids-2018 |
| Target dataset | cic-ids-2017 |
| Source raw rows | 4,000,000 |
| Source unique feature hashes | 3,169,336 |
| Source duplicate rows | 830,664 |
| Conflicting duplicate groups | 5 |
| Source rows after dedup | 3,169,331 |
| Source train rows | 2,535,464 |
| Source validation rows | 633,867 |
| RF training rows | 1,000,000 |
| Logistic training rows | 300,000 |
| Feature-selection rows | 300,000 |
| Target raw rows | 1,712,807 |
| Target overlap removed | 2,217 |
| Target overlap attacks | 68 |
| Target rows | 1,710,590 |
| Target attacks | 289,481 |
| RF trees | 100 |
| Pruned-set width | 20 |
| Seed | 42 |

## Feature sets

| Set | Features | Columns |
|---|---|---|
| top5 | 5 | `fwd_init_win_bytes`, `fin_flag_count`, `fwd_seg_size_min`, `flow_bytes_per_s`, `flow_iat_mean` |
| top10 | 10 | `fwd_init_win_bytes`, `fin_flag_count`, `fwd_seg_size_min`, `flow_bytes_per_s`, `flow_iat_mean`, `fwd_iat_min`, `bwd_packets_per_s`, `flow_packets_per_s`, `fwd_packets_per_s`, `bwd_packet_length_std` |
| top15 | 15 | `fwd_init_win_bytes`, `fin_flag_count`, `fwd_seg_size_min`, `flow_bytes_per_s`, `flow_iat_mean`, `fwd_iat_min`, `bwd_packets_per_s`, `flow_packets_per_s`, `fwd_packets_per_s`, `bwd_packet_length_std`, `syn_flag_count`, `bwd_init_win_bytes`, `flow_iat_min`, `rst_flag_count`, `flow_iat_max` |
| top20 | 20 | `fwd_init_win_bytes`, `fin_flag_count`, `fwd_seg_size_min`, `flow_bytes_per_s`, `flow_iat_mean`, `fwd_iat_min`, `bwd_packets_per_s`, `flow_packets_per_s`, `fwd_packets_per_s`, `bwd_packet_length_std`, `syn_flag_count`, `bwd_init_win_bytes`, `flow_iat_min`, `rst_flag_count`, `flow_iat_max`, `flow_duration`, `packet_length_std`, `packet_length_variance`, `subflow_bwd_bytes`, `bwd_packet_length_min` |
| top20_pruned | 20 | `fwd_init_win_bytes`, `fin_flag_count`, `fwd_seg_size_min`, `flow_bytes_per_s`, `flow_iat_mean`, `fwd_iat_min`, `bwd_packet_length_std`, `syn_flag_count`, `bwd_init_win_bytes`, `flow_iat_min`, `rst_flag_count`, `packet_length_std`, `subflow_bwd_bytes`, `bwd_packet_length_min`, `packet_length_min`, `flow_iat_std`, `fwd_iat_mean`, `fwd_packet_length_std`, `fwd_act_data_pkts`, `idle_max` |

## Results at the source-F1 threshold

| Feature set | Model | Features | Threshold | ROC-AUC | PR-AUC | F1 | Precision | Recall | FPR | Brier | Recall @ 1% target FPR |
|---|---|---|---|---|---|---|---|---|---|---|---|
| top20_pruned | rf | 20 | 0.586 | 0.9463 | 0.6839 | 0.030 | 0.848 | 0.015 | 0.06% | 0.1023 | 0.016 |
| top15 | logistic | 15 | 0.622 | 0.9021 | 0.5530 | 0.605 | 0.532 | 0.701 | 12.55% | 0.1401 | 0.033 |
| top10 | logistic | 10 | 0.611 | 0.8738 | 0.4599 | 0.548 | 0.486 | 0.629 | 13.57% | 0.1621 | 0.000 |
| top10 | rf | 10 | 0.889 | 0.8659 | 0.5249 | 0.033 | 0.165 | 0.018 | 1.89% | 0.1366 | 0.008 |
| top15 | rf | 15 | 0.622 | 0.8648 | 0.5439 | 0.021 | 0.204 | 0.011 | 0.89% | 0.1420 | 0.012 |
| top20 | rf | 20 | 0.441 | 0.8633 | 0.4907 | 0.017 | 0.930 | 0.008 | 0.01% | 0.1411 | 0.009 |
| top5 | rf | 5 | 0.538 | 0.8062 | 0.3563 | 0.029 | 0.113 | 0.017 | 2.64% | 0.1688 | 0.000 |
| top5 | logistic | 5 | 0.875 | 0.7726 | 0.3103 | 0.059 | 0.071 | 0.051 | 13.68% | 0.2393 | 0.000 |
| top20 | logistic | 20 | 0.467 | 0.6442 | 0.3671 | 0.402 | 0.567 | 0.311 | 4.84% | 0.1513 | 0.009 |
| top20_pruned | logistic | 20 | 0.547 | 0.6271 | 0.3235 | 0.373 | 0.382 | 0.364 | 11.99% | 0.1814 | 0.012 |

## At the source-1% FPR threshold

| Feature set | Model | F1 | Precision | Recall | FPR | ROC-AUC |
|---|---|---|---|---|---|---|
| top20_pruned | rf | 0.513 | 0.347 | 0.983 | 37.71% | 0.9463 |
| top15 | logistic | 0.665 | 0.523 | 0.911 | 16.93% | 0.9021 |
| top10 | logistic | 0.638 | 0.517 | 0.832 | 15.84% | 0.8738 |
| top10 | rf | 0.512 | 0.346 | 0.989 | 38.13% | 0.8659 |
| top15 | rf | 0.511 | 0.346 | 0.977 | 37.66% | 0.8648 |
| top20 | rf | 0.519 | 0.353 | 0.982 | 36.72% | 0.8633 |
| top5 | rf | 0.289 | 0.376 | 0.235 | 7.95% | 0.8062 |
| top5 | logistic | 0.323 | 0.309 | 0.339 | 15.44% | 0.7726 |
| top20 | logistic | 0.407 | 0.550 | 0.324 | 5.39% | 0.6442 |
| top20_pruned | logistic | 0.373 | 0.377 | 0.369 | 12.44% | 0.6271 |

## At 1% target FPR (threshold fitted on the target; oracle)

| Feature set | Model | Threshold | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|
| top20_pruned | rf | 0.473 | 0.784 | 0.016 | 0.031 | 0.09% |
| top15 | logistic | 0.982 | 0.633 | 0.033 | 0.062 | 0.39% |
| top10 | logistic | 1.000 | 0.000 | 0.000 | 0.000 | 0.00% |
| top10 | rf | 0.891 | 0.145 | 0.008 | 0.015 | 0.94% |
| top15 | rf | 0.401 | 0.201 | 0.012 | 0.022 | 0.94% |
| top20 | rf | 0.383 | 0.918 | 0.009 | 0.017 | 0.02% |
| top5 | rf | 1.000 | 0.000 | 0.000 | 0.000 | 0.34% |
| top5 | logistic | 0.972 | 0.049 | 0.000 | 0.001 | 0.13% |
| top20 | logistic | 0.980 | 0.255 | 0.009 | 0.017 | 0.52% |
| top20_pruned | logistic | 0.986 | 0.223 | 0.012 | 0.023 | 0.84% |

## Per day on CIC-IDS2017 at the source-F1 threshold

Best ranking model: `top20_pruned / rf`.

| Date | Rows | Attacks | Recall | FPR | Mean probability |
|---|---|---|---|---|---|
| 2017-07-07 | 345,989 | 98,591 | 0.001 | 0.04% | 0.081 |
| 2017-07-05 | 458,839 | 177,067 | 0.006 | 0.03% | 0.122 |
| 2017-07-03 | 350,004 | 0 | — | 0.04% | 0.030 |
| 2017-07-06 | 259,487 | 6,851 | 0.490 | 0.16% | 0.037 |
| 2017-07-04 | 296,271 | 6,972 | 0.000 | 0.03% | 0.026 |

## Per family on CIC-IDS2017 at the source-F1 threshold

Best ranking model: `top20_pruned / rf`.

| Family | Rows | Attacks | Recall | Mean probability | Alarm rate |
|---|---|---|---|---|---|
| BENIGN | 1,421,109 | 0 | — | — | 0.06% |
| DoS Hulk | 158,449 | 158,449 | 0.000 | 0.280 | 0.00% |
| DDoS | 95,144 | 95,144 | 0.000 | 0.226 | 0.00% |
| DoS GoldenEye | 7,567 | 7,567 | 0.000 | 0.279 | 0.00% |
| Infiltration - Portscan | 4,714 | 4,714 | 0.712 | 0.658 | 71.17% |
| FTP-Patator | 3,972 | 3,972 | 0.000 | 0.007 | 0.00% |
| DoS Slowloris | 3,592 | 3,592 | 0.288 | 0.395 | 28.79% |
| DoS Slowhttptest - Attempted | 3,361 | 3,361 | 0.000 | 0.014 | 0.00% |
| SSH-Patator | 2,961 | 2,961 | 0.000 | 0.086 | 0.00% |
| DoS Slowhttptest | 1,730 | 1,730 | 0.000 | 0.182 | 0.00% |
| DoS Slowloris - Attempted | 1,705 | 1,705 | 0.000 | 0.009 | 0.00% |
| Portscan | 1,541 | 1,541 | 0.045 | 0.195 | 4.48% |
| Web Attack - Brute Force - Attempted | 1,292 | 1,292 | 0.001 | 0.010 | 0.08% |
| Botnet - Attempted | 1,170 | 1,170 | 0.000 | 0.362 | 0.00% |
| Botnet | 736 | 736 | 0.000 | 0.096 | 0.00% |
| Web Attack - XSS - Attempted | 655 | 655 | 0.000 | 0.007 | 0.00% |
| DoS Hulk - Attempted | 575 | 575 | 0.000 | 0.010 | 0.00% |
| DoS GoldenEye - Attempted | 77 | 77 | 0.000 | 0.006 | 0.00% |
| Web Attack - Brute Force | 73 | 73 | 0.000 | 0.110 | 0.00% |
| Infiltration - Attempted | 45 | 45 | 0.000 | 0.372 | 0.00% |

## Friday day-split subset at the source-F1 threshold

| Feature set | Model | Rows | Attacks | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|
| top20_pruned | rf | 345,989 | 98,591 | 0.421 | 0.001 | 0.001 | 0.04% |
| top15 | logistic | 345,989 | 98,591 | 0.559 | 0.317 | 0.404 | 9.93% |
| top10 | logistic | 345,989 | 98,591 | 0.607 | 0.420 | 0.496 | 10.84% |
| top10 | rf | 345,989 | 98,591 | 0.327 | 0.015 | 0.029 | 1.24% |
| top15 | rf | 345,989 | 98,591 | 0.498 | 0.014 | 0.027 | 0.56% |
| top20 | rf | 345,989 | 98,591 | 0.980 | 0.012 | 0.024 | 0.01% |
| top5 | rf | 345,989 | 98,591 | 0.044 | 0.001 | 0.001 | 0.60% |
| top5 | logistic | 345,989 | 98,591 | 0.016 | 0.004 | 0.007 | 10.83% |
| top20 | logistic | 345,989 | 98,591 | 0.833 | 0.484 | 0.613 | 3.86% |
| top20_pruned | logistic | 345,989 | 98,591 | 0.655 | 0.519 | 0.579 | 10.90% |

## Key findings

- **Best ranking: `top20_pruned / rf`** — ROC-AUC 0.9463, PR-AUC 0.6839, F1 0.030, precision 0.848, recall 0.015, FPR 0.06%, recall at 1% target FPR 0.016.
- **Best F1: `top15 / logistic`** — ROC-AUC 0.9021, PR-AUC 0.5530, F1 0.605, precision 0.532, recall 0.701, FPR 12.55%, recall at 1% target FPR 0.033.
- **Operating point (top20_pruned / rf)** — the source-F1 threshold gives 1.5% recall at 0.06% FPR. At the 1% target-FPR budget the best achievable recall is 1.6% (at 0.09% FPR); that threshold must be estimated from local benign traffic rather than source labels.
- **Collinearity check** — `top20_pruned / rf` reaches ROC-AUC 0.9463, versus 0.8633 for `top20 / rf`.
- **Weak families for the best model:** `DoS Hulk` (158,449 attacks, recall 0.00), `DDoS` (95,144 attacks, recall 0.00), `DoS GoldenEye` (7,567 attacks, recall 0.00), `FTP-Patator` (3,972 attacks, recall 0.00), `DoS Slowloris` (3,592 attacks, recall 0.29).

## Caveats

- The 2018 sample is file-balanced (400k rows per source file), so its
  attack prevalence is a sampling artifact; compare AUC and PR-AUC rather
  than raw accuracy.
- Source duplicates are removed before splitting. The source validation
  split is stratified by binary label, not temporal, because the target
  is 2017 and the 2018 sample is only used to fit and calibrate.
- Target rows whose canonical flow-feature hash also appears in the source
  before evaluation, so an exact cross-dataset duplicate is never both
  fitted and tested. The removed counts are in the protocol table.
- Feature selection uses source labels only. Sets are therefore deployable
  for a 2018-trained model, but they are not optimised for 2017.
- Top-k by univariate correlation can contain near-duplicate columns (for
  example `packet_length_std` and `packet_length_variance`). The pruned
  variant drops features with |Spearman| > 0.95 against an already selected
  column.
- The source-F1 and source-1% FPR operating points are not adapted to the
  target. The 1% target-FPR row is an oracle diagnostic that separates
  ranking quality from threshold shift.

