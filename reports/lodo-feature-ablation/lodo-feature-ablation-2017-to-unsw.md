# LODO feature-subset ablation: CIC-IDS2017 → CIC-UNSW-NB15

Train on the 2017 day-split train+test rows, calibrate and select the
threshold on the 2017 validation day, evaluate on UNSW 18 Feb. The target
labels are never used for fitting, calibration or threshold selection; the
`target_fpr_1pct` column is an oracle upper bound.

## Protocol

| Item | Value |
|---|---|
| Source train rows | 1,452,925 |
| Source val rows | 259,882 |
| Target test rows | 685,395 |
| Target attacks | 48,510 |
| RF trees | 100 |
| RF rows | 1,452,925 |
| Logistic rows | 300,000 |
| Seed | 42 |

## Results at the source-F1 threshold

| Feature set | Model | Features | ROC-AUC | PR-AUC | F1 | Recall | FPR | Recall @ 1% target FPR |
|---|---|---|---|---|---|---|---|---|
| source_stable5 | logistic | 5 | 0.7109 | 0.4460 | 0.648 | 0.672 | 3.05% | 0.000 |
| stable5 | logistic | 5 | 0.7084 | 0.1398 | 0.000 | 0.000 | 0.28% | 0.037 |
| stable5 | rf | 5 | 0.6871 | 0.1265 | 0.000 | 0.000 | 2.29% | 0.000 |
| drop_reversed | logistic | 53 | 0.6560 | 0.1179 | 0.058 | 0.049 | 5.06% | 0.000 |
| full | logistic | 77 | 0.6054 | 0.0931 | 0.049 | 0.056 | 9.27% | 0.000 |
| source_stable20 | rf | 20 | 0.5926 | 0.1094 | 0.208 | 0.515 | 26.24% | 0.000 |
| stable9 | logistic | 9 | 0.5683 | 0.0819 | 0.002 | 0.001 | 0.28% | 0.001 |
| source_stable15 | rf | 15 | 0.5079 | 0.0712 | 0.000 | 0.000 | 0.29% | 0.000 |
| source_stable20 | logistic | 20 | 0.4724 | 0.0696 | 0.000 | 0.000 | 0.04% | 0.000 |
| stable9 | rf | 9 | 0.4687 | 0.0654 | 0.001 | 0.001 | 3.17% | 0.000 |
| source_stable5 | rf | 5 | 0.4384 | 0.0642 | 0.000 | 0.000 | 0.00% | 0.000 |
| full | rf | 77 | 0.3997 | 0.0606 | 0.085 | 0.413 | 63.34% | 0.000 |
| source_stable10 | logistic | 10 | 0.3802 | 0.0573 | 0.000 | 0.000 | 0.02% | 0.000 |
| source_stable15 | logistic | 15 | 0.3778 | 0.0569 | 0.023 | 0.015 | 2.68% | 0.000 |
| drop_reversed | rf | 53 | 0.2931 | 0.0505 | 0.020 | 0.073 | 46.63% | 0.000 |
| source_stable10 | rf | 10 | 0.1657 | 0.0548 | 0.000 | 0.000 | 0.00% | 0.000 |

## Key findings

- **Best ranking: `source_stable5 / logistic`** — AUC 0.7109, PR-AUC 0.4460, F1 0.648, recall 0.672, FPR 3.05%, recall at 1% target FPR 0.000.
- **Best F1: `source_stable5 / logistic`** — AUC 0.7109, PR-AUC 0.4460, F1 0.648, recall 0.672, FPR 3.05%, recall at 1% target FPR 0.000.
- **Full RF baseline** — AUC 0.3997, F1 0.085, FPR 63.34%.
- **Caveat:** the best F1 set does not deliver recall at a 1% target FPR. Its ROC curve has a cliff between ~0.03% and ~3% FPR, so the gain is only usable if a ~3% FPR budget is acceptable.

## Source-1% FPR threshold

| Feature set | Model | F1 | Recall | FPR |
|---|---|---|---|---|
| source_stable5 | logistic | 0.648 | 0.672 | 3.05% |
| stable5 | logistic | 0.000 | 0.000 | 0.01% |
| stable5 | rf | 0.000 | 0.000 | 0.00% |
| drop_reversed | logistic | 0.000 | 0.000 | 0.01% |
| full | logistic | 0.050 | 0.058 | 9.56% |
| source_stable20 | rf | 0.000 | 0.000 | 0.00% |
| stable9 | logistic | 0.002 | 0.001 | 0.28% |
| source_stable15 | rf | 0.000 | 0.000 | 0.04% |
| source_stable20 | logistic | 0.000 | 0.000 | 0.05% |
| stable9 | rf | 0.000 | 0.000 | 0.00% |
| source_stable5 | rf | 0.000 | 0.000 | 0.00% |
| full | rf | 0.095 | 0.481 | 65.89% |
| source_stable10 | logistic | 0.000 | 0.000 | 0.04% |
| source_stable15 | logistic | 0.020 | 0.017 | 5.16% |
| drop_reversed | rf | 0.096 | 0.549 | 75.49% |
| source_stable10 | rf | 0.000 | 0.000 | 0.00% |

## Best sets by target AUC

### source_stable5 / logistic

- Features (5): `syn_flag_count`, `bwd_packet_length_min`, `protocol`, `fwd_seg_size_min`, `packet_length_min`

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.797 | 0.149 |
| Fuzzers | 15,053 | 0.557 | 0.109 |
| Reconnaissance | 7,420 | 0.571 | 0.113 |
| Generic | 2,673 | 0.683 | 0.127 |
| DoS | 2,647 | 0.730 | 0.137 |
| Shellcode | 961 | 0.479 | 0.095 |
| Backdoor | 290 | 0.700 | 0.134 |
| Analysis | 279 | 0.996 | 0.181 |
| Worms | 137 | 0.591 | 0.115 |

### stable5 / logistic

- Features (5): `fwd_init_win_bytes`, `bwd_init_win_bytes`, `fin_flag_count`, `bwd_packet_length_min`, `bwd_iat_min`

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.000 | 0.014 |
| Fuzzers | 15,053 | 0.000 | 0.017 |
| Reconnaissance | 7,420 | 0.000 | 0.014 |
| Generic | 2,673 | 0.001 | 0.025 |
| DoS | 2,647 | 0.000 | 0.016 |
| Shellcode | 961 | 0.000 | 0.023 |
| Backdoor | 290 | 0.000 | 0.014 |
| Analysis | 279 | 0.000 | 0.014 |
| Worms | 137 | 0.000 | 0.016 |

### stable5 / rf

- Features (5): `fwd_init_win_bytes`, `bwd_init_win_bytes`, `fin_flag_count`, `bwd_packet_length_min`, `bwd_iat_min`

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.000 | 0.007 |
| Fuzzers | 15,053 | 0.000 | 0.012 |
| Reconnaissance | 7,420 | 0.000 | 0.008 |
| Generic | 2,673 | 0.001 | 0.020 |
| DoS | 2,647 | 0.000 | 0.009 |
| Shellcode | 961 | 0.000 | 0.018 |
| Backdoor | 290 | 0.000 | 0.006 |
| Analysis | 279 | 0.000 | 0.004 |
| Worms | 137 | 0.000 | 0.010 |

### drop_reversed / logistic

- Features (53): `active_max`, `active_mean`, `active_min`, `active_std`, `bwd_iat_max`, `bwd_iat_mean`, `bwd_iat_min`, `bwd_iat_std`, `bwd_iat_total`, `bwd_init_win_bytes`, `bwd_packet_length_min`, `bwd_packets_per_s`, `bwd_psh_flags`, `bwd_urg_flags`, `cwr_flag_count`, `down_up_ratio`, `ece_flag_count`, `fin_flag_count`, `flow_duration`, `flow_iat_max`, `flow_iat_mean`, `flow_iat_std`, `flow_packets_per_s`, `fwd_act_data_pkts`, `fwd_bulk_rate_avg`, `fwd_bytes_per_bulk_avg`, `fwd_iat_max`, `fwd_iat_mean`, `fwd_iat_std`, `fwd_iat_total`, `fwd_init_win_bytes`, `fwd_packet_length_max`, `fwd_packet_length_mean`, `fwd_packet_length_min`, `fwd_packet_length_std`, `fwd_packet_per_bulk_avg`, `fwd_packets_per_s`, `fwd_psh_flags`, `fwd_segment_size_avg`, `fwd_urg_flags`, `idle_max`, `idle_mean`, `idle_min`, `idle_std`, `packet_length_min`, `protocol`, `rst_flag_count`, `subflow_bwd_bytes`, `subflow_bwd_packets`, `subflow_fwd_bytes`, `subflow_fwd_packets`, `total_length_of_fwd_packets`, `urg_flag_count`

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.063 | 0.051 |
| Fuzzers | 15,053 | 0.035 | 0.053 |
| Reconnaissance | 7,420 | 0.037 | 0.062 |
| Generic | 2,673 | 0.084 | 0.051 |
| DoS | 2,647 | 0.042 | 0.043 |
| Shellcode | 961 | 0.026 | 0.052 |
| Backdoor | 290 | 0.048 | 0.055 |
| Analysis | 279 | 0.079 | 0.050 |
| Worms | 137 | 0.015 | 0.049 |

### full / logistic

- Features (77): `flow_duration`, `total_fwd_packets`, `total_backward_packets`, `total_length_of_fwd_packets`, `total_length_of_bwd_packets`, `fwd_packet_length_max`, `fwd_packet_length_min`, `fwd_packet_length_mean`, `fwd_packet_length_std`, `bwd_packet_length_max`, `bwd_packet_length_min`, `bwd_packet_length_mean`, `bwd_packet_length_std`, `flow_bytes_per_s`, `flow_packets_per_s`, `flow_iat_mean`, `flow_iat_std`, `flow_iat_max`, `flow_iat_min`, `fwd_iat_total`, `fwd_iat_mean`, `fwd_iat_std`, `fwd_iat_max`, `fwd_iat_min`, `bwd_iat_total`, `bwd_iat_mean`, `bwd_iat_std`, `bwd_iat_max`, `bwd_iat_min`, `fwd_psh_flags`, `bwd_psh_flags`, `fwd_urg_flags`, `bwd_urg_flags`, `fwd_header_length`, `bwd_header_length`, `fwd_packets_per_s`, `bwd_packets_per_s`, `packet_length_min`, `packet_length_max`, `packet_length_mean`, `packet_length_std`, `packet_length_variance`, `fin_flag_count`, `syn_flag_count`, `rst_flag_count`, `psh_flag_count`, `ack_flag_count`, `urg_flag_count`, `cwr_flag_count`, `ece_flag_count`, `down_up_ratio`, `average_packet_size`, `fwd_segment_size_avg`, `bwd_segment_size_avg`, `fwd_bytes_per_bulk_avg`, `fwd_packet_per_bulk_avg`, `fwd_bulk_rate_avg`, `bwd_bytes_per_bulk_avg`, `bwd_packet_per_bulk_avg`, `bwd_bulk_rate_avg`, `subflow_fwd_packets`, `subflow_fwd_bytes`, `subflow_bwd_packets`, `subflow_bwd_bytes`, `fwd_init_win_bytes`, `bwd_init_win_bytes`, `fwd_act_data_pkts`, `fwd_seg_size_min`, `active_mean`, `active_std`, `active_max`, `active_min`, `idle_mean`, `idle_std`, `idle_max`, `idle_min`, `protocol`

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.073 | 0.069 |
| Fuzzers | 15,053 | 0.041 | 0.042 |
| Reconnaissance | 7,420 | 0.037 | 0.040 |
| Generic | 2,673 | 0.097 | 0.085 |
| DoS | 2,647 | 0.046 | 0.045 |
| Shellcode | 961 | 0.027 | 0.031 |
| Backdoor | 290 | 0.048 | 0.070 |
| Analysis | 279 | 0.079 | 0.069 |
| Worms | 137 | 0.015 | 0.017 |

## Reading notes

- `stable5` and `stable9` use target labels to define the feature set;
  they are an oracle ceiling, not a deployable rule.
- `source_stable*` selects features using only 2017 labels, so it is the
  fair zero-shot comparison.
- AUC/PR-AUC measure ranking; F1/FPR at the source threshold measure
  transfer of the operating point. The target-1% FPR column isolates
  ranking from threshold shift.
