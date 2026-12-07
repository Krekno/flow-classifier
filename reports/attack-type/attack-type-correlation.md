# Feature association by attack type

Each attack family is compared with benign traffic only. The effect size
is the rank-biserial correlation (`2·AUC−1`); positive means larger
feature values are associated with that attack family. `-999` is treated
as missing. Families below the minimum sample size are excluded.

## Samples

| Dataset | Sampled rows | Benign sample | Included families | Skipped families |
|---|---|---|---|---|
| CIC-IDS2017 | 500,000 | 200,000 | DoS, DDoS, Brute Force, Portscan, Web Attack, Botnet | Infiltration, Heartbleed |
| CIC-UNSW-NB15 | 500,000 | 200,000 | Exploits, Fuzzers, Reconnaissance, Generic, DoS, Shellcode, Backdoor, Analysis, Worms | — |
| CSE-CIC-IDS2018 | 500,000 | 200,000 | DoS, DDoS, Brute Force, Botnet, Portscan | Infiltration, Web Attack |

## Family counts

| Dataset | Attack type | Attacks | Included |
|---|---|---|---|
| CIC-IDS2017 | DoS | 51,839 | yes |
| CIC-IDS2017 | DDoS | 27,772 | yes |
| CIC-IDS2017 | Brute Force | 2,010 | yes |
| CIC-IDS2017 | Portscan | 1,847 | yes |
| CIC-IDS2017 | Web Attack | 579 | yes |
| CIC-IDS2017 | Botnet | 538 | yes |
| CIC-IDS2017 | Infiltration | 21 | no |
| CIC-IDS2017 | Heartbleed | 3 | no |
| CIC-UNSW-NB15 | Exploits | 8,027 | yes |
| CIC-UNSW-NB15 | Fuzzers | 6,760 | yes |
| CIC-UNSW-NB15 | Reconnaissance | 3,184 | yes |
| CIC-UNSW-NB15 | Generic | 1,153 | yes |
| CIC-UNSW-NB15 | DoS | 1,146 | yes |
| CIC-UNSW-NB15 | Shellcode | 425 | yes |
| CIC-UNSW-NB15 | Backdoor | 115 | yes |
| CIC-UNSW-NB15 | Analysis | 97 | yes |
| CIC-UNSW-NB15 | Worms | 58 | yes |
| CSE-CIC-IDS2018 | DoS | 12,741 | yes |
| CSE-CIC-IDS2018 | DDoS | 10,168 | yes |
| CSE-CIC-IDS2018 | Brute Force | 3,134 | yes |
| CSE-CIC-IDS2018 | Botnet | 1,123 | yes |
| CSE-CIC-IDS2018 | Portscan | 614 | yes |
| CSE-CIC-IDS2018 | Infiltration | 6 | no |
| CSE-CIC-IDS2018 | Web Attack | 3 | no |

## Key findings

- **Botnet**: stable signal `subflow_bwd_bytes` (CIC-IDS2017 -0.90, CSE-CIC-IDS2018 -0.77); largest reversal `fwd_packet_length_mean` (CIC-IDS2017 -0.64, CSE-CIC-IDS2018 +0.38).
- **Brute Force**: stable signal `fwd_seg_size_min` (CIC-IDS2017 +0.85, CSE-CIC-IDS2018 +0.99); largest reversal `flow_duration` (CIC-IDS2017 +0.58, CSE-CIC-IDS2018 -0.73).
- **DDoS**: stable signal `bwd_packet_length_std` (CIC-IDS2017 +1.00, CSE-CIC-IDS2018 +0.56).
- **DoS**: stable signal `fwd_init_win_bytes` (CIC-IDS2017 +0.74, CIC-UNSW-NB15 +0.76, CSE-CIC-IDS2018 +0.98); largest reversal `fwd_seg_size_min` (CIC-IDS2017 +0.63, CIC-UNSW-NB15 -0.69, CSE-CIC-IDS2018 +0.98).
- **Portscan**: stable signal `fwd_packet_length_mean` (CIC-IDS2017 -0.90, CSE-CIC-IDS2018 -0.89).

## Top features per family

### CIC-IDS2017

**DoS**

| Feature | Rank-biserial |
|---|---|
| bwd_packet_length_std | +0.924 |
| packet_length_std | +0.917 |
| packet_length_variance | +0.917 |
| packet_length_max | +0.905 |
| bwd_packet_length_max | +0.885 |

**DDoS**

| Feature | Rank-biserial |
|---|---|
| bwd_packet_length_std | +1.000 |
| packet_length_variance | +0.999 |
| packet_length_std | +0.999 |
| bwd_packet_length_max | +0.996 |
| bwd_packet_length_mean | +0.996 |

**Brute Force**

| Feature | Rank-biserial |
|---|---|
| down_up_ratio | +0.968 |
| fwd_psh_flags | +0.926 |
| psh_flag_count | +0.908 |
| bwd_psh_flags | +0.892 |
| bwd_header_length | +0.863 |

**Portscan**

| Feature | Rank-biserial |
|---|---|
| fwd_packet_length_mean | -0.902 |
| fwd_segment_size_avg | -0.902 |
| bwd_segment_size_avg | -0.896 |
| bwd_packet_length_mean | -0.896 |
| subflow_fwd_bytes | -0.895 |

**Web Attack**

| Feature | Rank-biserial |
|---|---|
| flow_bytes_per_s | -0.909 |
| bwd_iat_min | +0.882 |
| down_up_ratio | -0.858 |
| subflow_bwd_bytes | -0.854 |
| fwd_seg_size_min | +0.854 |

**Botnet**

| Feature | Rank-biserial |
|---|---|
| bwd_segment_size_avg | -0.896 |
| bwd_packet_length_mean | -0.896 |
| subflow_bwd_bytes | -0.896 |
| packet_length_mean | -0.837 |
| average_packet_size | -0.837 |

### CIC-UNSW-NB15

**Exploits**

| Feature | Rank-biserial |
|---|---|
| fwd_init_win_bytes | +0.851 |
| bwd_packets_per_s | -0.778 |
| flow_iat_mean | +0.740 |
| flow_packets_per_s | -0.736 |
| fwd_packets_per_s | -0.718 |

**Fuzzers**

| Feature | Rank-biserial |
|---|---|
| bwd_packets_per_s | -0.835 |
| total_length_of_bwd_packets | -0.783 |
| bwd_packet_length_max | -0.774 |
| fwd_init_win_bytes | +0.770 |
| down_up_ratio | -0.758 |

**Reconnaissance**

| Feature | Rank-biserial |
|---|---|
| bwd_packet_per_bulk_avg | -0.872 |
| fwd_init_win_bytes | +0.872 |
| bwd_bytes_per_bulk_avg | -0.872 |
| bwd_bulk_rate_avg | -0.871 |
| total_length_of_bwd_packets | -0.870 |

**Generic**

| Feature | Rank-biserial |
|---|---|
| bwd_packets_per_s | -0.794 |
| fwd_seg_size_min | -0.714 |
| psh_flag_count | -0.669 |
| fwd_iat_mean | +0.648 |
| fwd_packets_per_s | -0.639 |

**DoS**

| Feature | Rank-biserial |
|---|---|
| bwd_packets_per_s | -0.786 |
| fwd_init_win_bytes | +0.765 |
| fwd_seg_size_min | -0.691 |
| flow_iat_mean | +0.683 |
| flow_packets_per_s | -0.677 |

**Shellcode**

| Feature | Rank-biserial |
|---|---|
| bwd_packet_per_bulk_avg | -0.873 |
| bwd_bulk_rate_avg | -0.873 |
| bwd_bytes_per_bulk_avg | -0.873 |
| total_length_of_bwd_packets | -0.871 |
| bwd_segment_size_avg | -0.871 |

**Backdoor**

| Feature | Rank-biserial |
|---|---|
| bwd_packets_per_s | -0.807 |
| flow_bytes_per_s | -0.795 |
| flow_iat_mean | +0.792 |
| bwd_bulk_rate_avg | -0.782 |
| flow_packets_per_s | -0.778 |

**Analysis**

| Feature | Rank-biserial |
|---|---|
| bwd_iat_mean | +0.962 |
| bwd_packets_per_s | -0.955 |
| flow_iat_mean | +0.949 |
| flow_packets_per_s | -0.944 |
| fwd_iat_mean | +0.915 |

**Worms**

| Feature | Rank-biserial |
|---|---|
| fwd_init_win_bytes | +0.819 |
| bwd_packets_per_s | -0.780 |
| bwd_bulk_rate_avg | -0.779 |
| psh_flag_count | -0.758 |
| bwd_packet_length_std | -0.720 |

### CSE-CIC-IDS2018

**DoS**

| Feature | Rank-biserial |
|---|---|
| fwd_seg_size_min | +0.983 |
| fwd_init_win_bytes | +0.975 |
| fin_flag_count | +0.790 |
| fwd_iat_min | +0.620 |
| bwd_packet_length_std | +0.510 |

**DDoS**

| Feature | Rank-biserial |
|---|---|
| fwd_init_win_bytes | +0.870 |
| fin_flag_count | +0.739 |
| cwr_flag_count | +0.704 |
| ece_flag_count | +0.588 |
| bwd_packet_length_std | +0.564 |

**Brute Force**

| Feature | Rank-biserial |
|---|---|
| fwd_seg_size_min | +0.993 |
| fwd_init_win_bytes | +0.978 |
| flow_iat_mean | -0.824 |
| fwd_packets_per_s | +0.807 |
| flow_packets_per_s | +0.807 |

**Botnet**

| Feature | Rank-biserial |
|---|---|
| fin_flag_count | +0.806 |
| subflow_bwd_bytes | -0.771 |
| bwd_packet_length_mean | -0.769 |
| bwd_segment_size_avg | -0.769 |
| cwr_flag_count | +0.704 |

**Portscan**

| Feature | Rank-biserial |
|---|---|
| fwd_seg_size_min | +0.906 |
| fwd_packet_length_mean | -0.890 |
| fwd_segment_size_avg | -0.890 |
| packet_length_mean | -0.887 |
| average_packet_size | -0.887 |

## Shared attack types

Families present in at least two datasets, with the features that change most across captures.

### Botnet

| Feature | CIC-IDS2017 | CSE-CIC-IDS2018 | Delta |
|---|---|---|---|
| bwd_packet_length_mean | -0.896 | -0.769 | 0.127 |
| bwd_segment_size_avg | -0.896 | -0.769 | 0.127 |
| subflow_bwd_bytes | -0.896 | -0.771 | 0.125 |
| average_packet_size | -0.837 | -0.630 | 0.208 |
| packet_length_mean | -0.837 | -0.630 | 0.208 |
| fin_flag_count | +0.019 | +0.806 | 0.787 |
| total_length_of_bwd_packets | -0.780 | -0.214 | 0.567 |
| cwr_flag_count | -0.001 | +0.704 | 0.705 |
| fwd_seg_size_min | +0.656 | +0.414 | 0.242 |
| fwd_segment_size_avg | -0.644 | +0.376 | 1.020 |
| ece_flag_count | -0.000 | +0.588 | 0.588 |

### Brute Force

| Feature | CIC-IDS2017 | CSE-CIC-IDS2018 | Delta |
|---|---|---|---|
| fwd_seg_size_min | +0.851 | +0.993 | 0.142 |
| fwd_init_win_bytes | +0.762 | +0.978 | 0.216 |
| down_up_ratio | +0.968 | +0.200 | 0.768 |
| fwd_psh_flags | +0.926 | -0.137 | 1.063 |
| psh_flag_count | +0.908 | -0.139 | 1.048 |
| bwd_psh_flags | +0.892 | -0.121 | 1.013 |
| bwd_header_length | +0.863 | +0.154 | 0.709 |
| fwd_act_data_pkts | +0.863 | -0.197 | 1.060 |
| total_backward_packets | +0.833 | -0.219 | 1.052 |
| flow_iat_mean | +0.394 | -0.824 | 1.218 |
| fwd_packets_per_s | -0.467 | +0.807 | 1.274 |
| flow_packets_per_s | -0.408 | +0.807 | 1.215 |

### DDoS

| Feature | CIC-IDS2017 | CSE-CIC-IDS2018 | Delta |
|---|---|---|---|
| bwd_packet_length_std | +1.000 | +0.564 | 0.436 |
| packet_length_variance | +0.999 | +0.487 | 0.512 |
| packet_length_std | +0.999 | +0.487 | 0.512 |
| bwd_packet_length_max | +0.996 | +0.344 | 0.653 |
| bwd_packet_length_mean | +0.996 | +0.496 | 0.501 |
| bwd_segment_size_avg | +0.996 | +0.496 | 0.501 |
| packet_length_max | +0.994 | +0.335 | 0.659 |
| subflow_bwd_bytes | +0.970 | +0.536 | 0.435 |
| fwd_init_win_bytes | +0.433 | +0.870 | 0.436 |
| fin_flag_count | +0.406 | +0.739 | 0.333 |
| cwr_flag_count | -0.001 | +0.704 | 0.705 |
| ece_flag_count | -0.000 | +0.588 | 0.588 |

### DoS

| Feature | CIC-IDS2017 | CIC-UNSW-NB15 | CSE-CIC-IDS2018 | Delta |
|---|---|---|---|---|
| fwd_seg_size_min | +0.633 | -0.691 | +0.983 | 1.673 |
| fwd_init_win_bytes | +0.742 | +0.765 | +0.975 | 0.233 |
| bwd_packet_length_std | +0.924 | -0.374 | +0.510 | 1.298 |
| packet_length_std | +0.917 | -0.214 | +0.454 | 1.131 |
| packet_length_variance | +0.917 | -0.214 | +0.454 | 1.131 |
| packet_length_max | +0.905 | -0.159 | +0.332 | 1.063 |
| bwd_packet_length_max | +0.885 | -0.394 | +0.337 | 1.279 |
| bwd_segment_size_avg | +0.883 | -0.381 | +0.423 | 1.264 |
| bwd_packet_length_mean | +0.883 | -0.381 | +0.423 | 1.264 |
| average_packet_size | +0.877 | -0.170 | +0.340 | 1.048 |
| fin_flag_count | +0.403 | +0.458 | +0.790 | 0.387 |
| bwd_packets_per_s | +0.138 | -0.786 | +0.084 | 0.924 |

### Portscan

| Feature | CIC-IDS2017 | CSE-CIC-IDS2018 | Delta |
|---|---|---|---|
| fwd_seg_size_min | +0.680 | +0.906 | 0.227 |
| fwd_packet_length_mean | -0.902 | -0.890 | 0.013 |
| fwd_segment_size_avg | -0.902 | -0.890 | 0.013 |
| bwd_packet_length_mean | -0.896 | -0.860 | 0.036 |
| bwd_segment_size_avg | -0.896 | -0.860 | 0.036 |
| subflow_fwd_bytes | -0.895 | -0.883 | 0.012 |
| average_packet_size | -0.895 | -0.887 | 0.008 |
| packet_length_mean | -0.895 | -0.887 | 0.008 |
| subflow_bwd_bytes | -0.895 | -0.859 | 0.036 |
| total_length_of_fwd_packets | -0.856 | -0.869 | 0.013 |
| packet_length_max | -0.859 | -0.867 | 0.008 |

## Figures

- Per-dataset family heatmaps: `reports/attack-type/figures/signature_<dataset>.png`
- Shared-family heatmaps: `reports/attack-type/figures/shared_<family>.png`

## Reading notes

- Family-vs-benign correlation describes the signature of that family; it
  does not measure how well the family is separated from other attacks.
- Attack families differ in size, capture conditions and sub-variants.
  The canonical family mapping is in `reports/attack-type/attack-type-label-map.csv`.
- A feature can correlate strongly with a family in one dataset and with
  the opposite sign in another; that is the signature of conditional
  shift (different attack mix or capture environment), not a bug.
