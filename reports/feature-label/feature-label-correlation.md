# Feature–malicious label correlation

Univariate association between each flow feature and the binary malicious
label, computed separately per dataset. The primary effect size is the
rank-biserial correlation `2 * AUC - 1`: positive means larger feature
values are associated with malicious flows. Spearman's rho is reported as
a cross-check. The `-999.0` sentinel is treated as missing; class-wise
missing rates are in the CSV.

## Samples

Samples are random reservoirs from the deduplicated data. The 2018 sample
is file-balanced (400k rows per source file), so its prevalence is a
sampling artifact rather than the natural rate; rank-biserial/AUC is
robust to that imbalance, Spearman's rho is not.

| Dataset | Rows | Malicious | Prevalence |
|---|---|---|---|
| CIC-IDS2017 | 300,000 | 50,972 | 16.99% |
| CIC-UNSW-NB15 | 300,000 | 12,768 | 4.26% |
| CSE-CIC-IDS2018 | 300,000 | 16,954 | 5.65% |

## Ranking per dataset

Top 15 features by absolute rank-biserial correlation.

### CIC-IDS2017

| Feature | Rank-biserial | Spearman | AUC | Coverage |
|---|---|---|---|---|
| bwd_packet_length_std | +0.889 | +0.624 | 0.945 | 100.0% |
| packet_length_std | +0.852 | +0.554 | 0.926 | 100.0% |
| packet_length_variance | +0.852 | +0.554 | 0.926 | 100.0% |
| packet_length_max | +0.841 | +0.547 | 0.921 | 100.0% |
| bwd_packet_length_max | +0.829 | +0.539 | 0.915 | 100.0% |
| rst_flag_count | +0.824 | +0.716 | 0.912 | 100.0% |
| bwd_segment_size_avg | +0.816 | +0.531 | 0.908 | 100.0% |
| bwd_packet_length_mean | +0.816 | +0.531 | 0.908 | 100.0% |
| average_packet_size | +0.808 | +0.526 | 0.904 | 100.0% |
| packet_length_mean | +0.808 | +0.526 | 0.904 | 100.0% |
| subflow_bwd_bytes | +0.795 | +0.517 | 0.898 | 100.0% |
| total_length_of_bwd_packets | +0.731 | +0.476 | 0.866 | 100.0% |
| syn_flag_count | +0.639 | +0.473 | 0.819 | 100.0% |
| fwd_init_win_bytes | +0.631 | +0.444 | 0.816 | 100.0% |
| packet_length_min | -0.594 | -0.414 | 0.203 | 100.0% |

### CIC-UNSW-NB15

| Feature | Rank-biserial | Spearman | AUC | Coverage |
|---|---|---|---|---|
| bwd_packets_per_s | -0.801 | -0.280 | 0.099 | 100.0% |
| fwd_init_win_bytes | +0.800 | +0.355 | 0.900 | 100.0% |
| flow_iat_mean | +0.716 | +0.250 | 0.858 | 100.0% |
| flow_packets_per_s | -0.707 | -0.247 | 0.146 | 100.0% |
| fwd_seg_size_min | -0.689 | -0.333 | 0.156 | 100.0% |
| fwd_packets_per_s | -0.677 | -0.237 | 0.162 | 100.0% |
| bwd_bulk_rate_avg | -0.663 | -0.232 | 0.168 | 100.0% |
| fwd_iat_mean | +0.662 | +0.231 | 0.831 | 100.0% |
| flow_bytes_per_s | -0.661 | -0.231 | 0.169 | 100.0% |
| psh_flag_count | -0.655 | -0.231 | 0.172 | 100.0% |
| total_length_of_bwd_packets | -0.599 | -0.210 | 0.200 | 100.0% |
| fwd_iat_std | +0.590 | +0.206 | 0.795 | 100.0% |
| down_up_ratio | -0.586 | -0.250 | 0.207 | 100.0% |
| flow_iat_std | +0.584 | +0.204 | 0.792 | 100.0% |
| bwd_init_win_bytes | +0.558 | +0.199 | 0.779 | 100.0% |

### CSE-CIC-IDS2018

| Feature | Rank-biserial | Spearman | AUC | Coverage |
|---|---|---|---|---|
| fwd_init_win_bytes | +0.891 | +0.392 | 0.946 | 100.0% |
| fwd_seg_size_min | +0.745 | +0.338 | 0.873 | 100.0% |
| fin_flag_count | +0.654 | +0.318 | 0.827 | 100.0% |
| flow_iat_min | -0.487 | -0.195 | 0.256 | 100.0% |
| syn_flag_count | +0.442 | +0.202 | 0.721 | 100.0% |
| bwd_packet_length_min | -0.430 | -0.194 | 0.285 | 100.0% |
| packet_length_min | -0.423 | -0.191 | 0.289 | 100.0% |
| fwd_packet_length_min | -0.422 | -0.191 | 0.289 | 100.0% |
| protocol | -0.419 | -0.197 | 0.290 | 100.0% |
| bwd_packet_length_std | +0.397 | +0.170 | 0.699 | 100.0% |
| fwd_iat_min | +0.397 | +0.162 | 0.699 | 100.0% |
| bwd_init_win_bytes | +0.387 | +0.170 | 0.694 | 100.0% |
| fwd_packet_length_std | +0.307 | +0.129 | 0.653 | 100.0% |
| packet_length_variance | +0.297 | +0.119 | 0.648 | 100.0% |
| packet_length_std | +0.297 | +0.119 | 0.648 | 100.0% |

## Key findings

- 24 of 77 features flip sign between 2017 and UNSW.
- 15 of 77 features flip sign between 2017 and 2018.
- 28 of 77 features flip sign between UNSW and 2018.
- Largest 2017↔UNSW reversal: `bwd_packet_length_std` (+0.889 → -0.510).
- Most stable associations: `fwd_init_win_bytes`, `bwd_init_win_bytes`, `fin_flag_count`.


## Largest sign flips: 2017 vs UNSW

| Feature | 2017 | UNSW | Delta |
|---|---|---|---|
| bwd_packet_length_std | +0.889 | -0.510 | -1.400 |
| bwd_packet_length_mean | +0.816 | -0.556 | -1.372 |
| bwd_segment_size_avg | +0.816 | -0.556 | -1.372 |
| bwd_packet_length_max | +0.829 | -0.538 | -1.367 |
| total_length_of_bwd_packets | +0.731 | -0.599 | -1.330 |
| fwd_seg_size_min | +0.579 | -0.689 | -1.267 |
| packet_length_variance | +0.852 | -0.350 | -1.203 |
| packet_length_std | +0.852 | -0.350 | -1.203 |
| packet_length_mean | +0.808 | -0.340 | -1.148 |
| average_packet_size | +0.808 | -0.333 | -1.142 |
| packet_length_max | +0.841 | -0.293 | -1.134 |
| bwd_bulk_rate_avg | +0.392 | -0.663 | -1.055 |
| psh_flag_count | +0.333 | -0.655 | -0.988 |
| bwd_header_length | +0.420 | -0.503 | -0.922 |
| fwd_header_length | +0.469 | -0.416 | -0.885 |
| total_backward_packets | +0.349 | -0.516 | -0.866 |
| bwd_packet_per_bulk_avg | +0.316 | -0.546 | -0.862 |
| bwd_bytes_per_bulk_avg | +0.352 | -0.501 | -0.853 |
| flow_bytes_per_s | +0.186 | -0.661 | -0.847 |
| flow_iat_min | -0.454 | +0.391 | +0.846 |

## Largest changes: 2017 vs UNSW

| Feature | 2017 | UNSW | Delta |
|---|---|---|---|
| rst_flag_count | +0.824 | -0.000 | -0.824 |
| subflow_bwd_bytes | +0.795 | -0.018 | -0.813 |
| bwd_packets_per_s | -0.075 | -0.801 | -0.726 |
| flow_iat_mean | +0.024 | +0.716 | +0.692 |
| flow_packets_per_s | -0.057 | -0.707 | -0.650 |
| fwd_packets_per_s | -0.043 | -0.677 | -0.634 |
| packet_length_min | -0.594 | -0.087 | +0.508 |
| fwd_packet_length_min | -0.593 | -0.088 | +0.505 |
| protocol | -0.592 | -0.090 | +0.501 |
| bwd_packet_length_min | -0.593 | -0.129 | +0.464 |
| fwd_packet_length_std | +0.443 | +0.011 | -0.432 |
| fwd_psh_flags | +0.340 | -0.001 | -0.342 |
| flow_iat_std | +0.250 | +0.584 | +0.333 |
| fwd_iat_mean | +0.329 | +0.662 | +0.333 |
| fwd_act_data_pkts | -0.106 | -0.430 | -0.324 |
| flow_iat_max | +0.225 | +0.498 | +0.273 |
| fwd_segment_size_avg | -0.254 | +0.002 | +0.256 |
| fwd_packet_length_mean | -0.254 | +0.002 | +0.256 |
| flow_duration | +0.213 | +0.462 | +0.249 |
| subflow_fwd_bytes | -0.187 | +0.005 | +0.192 |

## Largest sign flips: 2017 vs 2018

| Feature | 2017 | 2018 | Delta |
|---|---|---|---|
| rst_flag_count | +0.824 | -0.156 | -0.979 |
| fwd_iat_min | -0.226 | +0.397 | +0.623 |
| bwd_bulk_rate_avg | +0.392 | -0.065 | -0.457 |
| bwd_bytes_per_bulk_avg | +0.352 | -0.065 | -0.417 |
| fwd_iat_mean | +0.329 | -0.068 | -0.397 |
| bwd_packet_per_bulk_avg | +0.316 | -0.065 | -0.381 |
| fwd_packet_length_mean | -0.254 | +0.121 | +0.375 |
| fwd_segment_size_avg | -0.254 | +0.121 | +0.375 |
| flow_iat_max | +0.225 | -0.141 | -0.366 |
| flow_duration | +0.213 | -0.124 | -0.337 |
| flow_iat_std | +0.250 | -0.065 | -0.316 |
| subflow_fwd_bytes | -0.187 | +0.123 | +0.310 |
| bwd_packets_per_s | -0.075 | +0.212 | +0.287 |
| flow_packets_per_s | -0.057 | +0.211 | +0.268 |
| fwd_packet_length_max | -0.055 | +0.123 | +0.178 |

## Largest changes: 2017 vs 2018

| Feature | 2017 | 2018 | Delta |
|---|---|---|---|
| average_packet_size | +0.808 | +0.137 | -0.671 |
| packet_length_mean | +0.808 | +0.137 | -0.671 |
| packet_length_max | +0.841 | +0.187 | -0.654 |
| bwd_packet_length_max | +0.829 | +0.178 | -0.651 |
| bwd_packet_length_mean | +0.816 | +0.240 | -0.576 |
| bwd_segment_size_avg | +0.816 | +0.240 | -0.576 |
| total_length_of_bwd_packets | +0.731 | +0.165 | -0.566 |
| down_up_ratio | -0.524 | +0.041 | +0.565 |
| packet_length_std | +0.852 | +0.297 | -0.555 |
| packet_length_variance | +0.852 | +0.297 | -0.555 |
| subflow_bwd_bytes | +0.795 | +0.262 | -0.533 |
| bwd_packet_length_std | +0.889 | +0.397 | -0.492 |
| fwd_iat_max | +0.358 | -0.037 | -0.395 |
| fwd_iat_std | +0.401 | +0.043 | -0.358 |
| fwd_iat_total | +0.321 | -0.029 | -0.350 |
| total_fwd_packets | +0.395 | +0.077 | -0.318 |
| fwd_psh_flags | +0.340 | +0.029 | -0.312 |
| psh_flag_count | +0.333 | +0.049 | -0.284 |
| flow_iat_mean | +0.024 | -0.258 | -0.282 |
| bwd_iat_mean | +0.255 | -0.016 | -0.271 |

## Largest sign flips: UNSW vs 2018

| Feature | UNSW | 2018 | Delta |
|---|---|---|---|
| fwd_seg_size_min | -0.689 | +0.745 | +1.434 |
| bwd_packets_per_s | -0.801 | +0.212 | +1.013 |
| flow_iat_mean | +0.716 | -0.258 | -0.974 |
| flow_packets_per_s | -0.707 | +0.211 | +0.918 |
| bwd_packet_length_std | -0.510 | +0.397 | +0.908 |
| fwd_packets_per_s | -0.677 | +0.210 | +0.887 |
| flow_iat_min | +0.391 | -0.487 | -0.878 |
| bwd_packet_length_mean | -0.556 | +0.240 | +0.797 |
| bwd_segment_size_avg | -0.556 | +0.240 | +0.797 |
| bwd_header_length | -0.503 | +0.292 | +0.794 |
| total_length_of_bwd_packets | -0.599 | +0.165 | +0.764 |
| flow_bytes_per_s | -0.661 | +0.089 | +0.751 |
| fwd_iat_mean | +0.662 | -0.068 | -0.730 |
| bwd_packet_length_max | -0.538 | +0.178 | +0.716 |
| fwd_header_length | -0.416 | +0.234 | +0.650 |
| flow_iat_std | +0.584 | -0.065 | -0.649 |
| packet_length_variance | -0.350 | +0.297 | +0.647 |
| packet_length_std | -0.350 | +0.297 | +0.647 |
| flow_iat_max | +0.498 | -0.141 | -0.640 |
| total_backward_packets | -0.516 | +0.096 | +0.612 |

## Largest changes: UNSW vs 2018

| Feature | UNSW | 2018 | Delta |
|---|---|---|---|
| psh_flag_count | -0.655 | +0.049 | +0.704 |
| down_up_ratio | -0.586 | +0.041 | +0.627 |
| bwd_bulk_rate_avg | -0.663 | -0.065 | +0.599 |
| fwd_iat_max | +0.517 | -0.037 | -0.554 |
| fwd_iat_std | +0.590 | +0.043 | -0.547 |
| bwd_packet_per_bulk_avg | -0.546 | -0.065 | +0.481 |
| fwd_iat_total | +0.408 | -0.029 | -0.438 |
| bwd_bytes_per_bulk_avg | -0.501 | -0.065 | +0.437 |
| fwd_act_data_pkts | -0.430 | -0.030 | +0.400 |
| packet_length_min | -0.087 | -0.423 | -0.336 |
| fwd_packet_length_min | -0.088 | -0.422 | -0.334 |
| protocol | -0.090 | -0.419 | -0.329 |
| bwd_iat_mean | +0.291 | -0.016 | -0.308 |
| fin_flag_count | +0.348 | +0.654 | +0.306 |
| bwd_packet_length_min | -0.129 | -0.430 | -0.301 |
| fwd_packet_length_std | +0.011 | +0.307 | +0.296 |
| total_length_of_fwd_packets | -0.270 | +0.017 | +0.287 |
| subflow_bwd_bytes | -0.018 | +0.262 | +0.280 |
| bwd_iat_min | +0.376 | +0.127 | -0.249 |
| bwd_iat_max | +0.180 | -0.004 | -0.184 |

## Most stable associations

Features whose association keeps the same sign in every dataset and
exceeds |0.05| in each. These are the candidates for portable signal.

| Feature | CIC-IDS2017 | CIC-UNSW-NB15 | CSE-CIC-IDS2018 | Mean |rb| |
|---|---|---|---|---|
| fwd_init_win_bytes | +0.631 | +0.800 | +0.891 | 0.774 |
| bwd_init_win_bytes | +0.516 | +0.558 | +0.387 | 0.487 |
| fin_flag_count | +0.396 | +0.348 | +0.654 | 0.466 |
| bwd_packet_length_min | -0.593 | -0.129 | -0.430 | 0.384 |
| packet_length_min | -0.594 | -0.087 | -0.423 | 0.368 |
| fwd_packet_length_min | -0.593 | -0.088 | -0.422 | 0.368 |
| protocol | -0.592 | -0.090 | -0.419 | 0.367 |
| bwd_iat_min | +0.391 | +0.376 | +0.127 | 0.298 |
| bwd_iat_std | +0.350 | +0.230 | +0.096 | 0.225 |

## Figures

- Per-dataset bars: `reports/feature-label/figures/corr_<dataset>.png`
- Feature × dataset heatmap: `reports/feature-label/figures/corr_heatmap.png`
- Dumbbell comparisons: `reports/feature-label/figures/dumbbell_<left>_vs_<right>.png`
- Scatter comparisons: `reports/feature-label/figures/scatter_<left>_vs_<right>.png`

## Reading notes

- These are univariate associations. The Random Forest can exploit
  interactions, so a feature with a weak marginal correlation can still be
  important, and a strong marginal correlation can be redundant.
- A sign flip means the feature points in opposite directions in the two
  captures. This is the signature expected from a change in attack mix
  (e.g. DDoS in 2017 versus Exploits/Fuzzers in UNSW) or from a change in
  capture/feature-extraction behaviour.
- Correlation is not causation; use the per-family tables and the LODO
  ablations to decide which features to drop or normalise.
- Spearman's rho is attenuated by class prevalence (17% attacks in 2017
  versus 4% in UNSW), so compare signs and rank-biserial magnitudes across
  datasets rather than the absolute rho values.
