# Experiment log

This is the single index of every experiment run for the flow-classifier
project. It covers the data build, the Random Forest protocols, the
domain-shift diagnostics, the CSE-CIC-IDS2018 external evaluation, the
reverse-direction feature ablation and the separate Energy-based Flow
Classifier (EFC) experiment. All numbers are copied
from saved artifacts under `runs/`, `experiments/`, `data/processed/` and
`reports/`; generated summaries are referenced at the end of each section.

Headline references:

- `reports/rf-summary/summary.md` — generated RF run summary
- `reports/external-2018/summary.md` — external 2018 evaluation
- `reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md` — reverse-direction feature ablation
- `reports/efc/summary.md` — consolidated EFC results
- `docs/REPORT.md` — narrative report
- `docs/SUNUM_TR.pdf` — short Turkish class summary (source: `docs/SUNUM_TR.md`, built with `scripts/build_turkish_pdf.py`)

## 1. Common setup

### 1.1 Data

Two datasets are used for training and in-domain evaluation, plus one external
dataset for the final cross-environment check.

| Dataset | Raw rows | Post-dedup rows | Benign | Attacks | Attack share | Duplicate rate |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 2,099,976 | 1,712,807 | 1,423,258 | 289,549 | 16.90% | 18.4% |
| CIC-UNSW-NB15 | 3,540,241 | 1,903,290 | 1,823,243 | 80,047 | 4.21% | 46.2% |
| **Combined** | **5,640,217** | **3,616,097** | **3,246,501** | **369,596** | **10.22%** | — |
| CSE-CIC-IDS2018 (external sample) | — | 4,000,000 | 3,778,231 | 221,769 | 5.54% | — |

Label mapping is binary: `BENIGN`, `Benign` and `0` map to benign; every other
label, including `- Attempted` labels, maps to attack. Exact duplicate feature
vectors are removed before splitting. Duplicate groups with conflicting binary
labels are dropped.

Split integrity is checked after building `data/processed/dataset.parquet`:

| Check | Result |
|---|---:|
| Rows | 3,616,097 |
| Overlapping feature hashes across splits | 0 |
| Conflicting-label duplicate groups | 0 |
| Cross-dataset feature-hash matches | 0 |

Sources: `data/processed/audit.json`, `data/processed/verify_time.json`,
`data/processed/verify_day.json`, `data/processed/split_summary.json`.

### 1.2 Features and preprocessing

The model uses 76 CICFlowMeter flow statistics plus the transport protocol
(`Protocol`), for 77 features. Preprocessing for the Random Forest:

1. Cast all feature columns to numeric.
2. Replace `±inf` with `NaN`.
3. Fill missing values with the sentinel `-999.0`.
4. Cast to `float32`.

The sentinel is not a valid CICFlowMeter value, so inference does not depend on
scikit-learn's version-specific NaN handling.

### 1.3 Random Forest

```python
RandomForestClassifier(
    n_estimators=150,
    max_depth=25,
    min_samples_leaf=50,
    max_leaf_nodes=16384,
    max_features="sqrt",
    class_weight="balanced_subsample",
    bootstrap=True,
    n_jobs=16,
    random_state=42,
)
```

An isotonic calibrator is fitted on up to 200,000 validation rows and applied
before threshold selection and test scoring. The default operating threshold is
the validation threshold with the best F1 score. Fixed-0.5 and target-FPR
thresholds are also saved for sensitivity analysis. LODO folds use 100 trees.

### 1.4 Protocols

| Protocol | Train | Validation | Test |
|---|---|---|---|
| Chronological (`split_time`) | first 70% of each source file by timestamp | next 15% | final 15% |
| Cross-day (`split_day`) | 2017 Mon–Wed; UNSW 22 Jan | 2017 Thu; UNSW 17 Feb | 2017 Fri; UNSW 18 Feb |
| LODO | all source train + test rows | source validation rows | target test day |
| External 2018 | not used for fitting | not used | 4M reservoir sample, 400k rows/file |

The LODO threshold is chosen on **source** validation data and applied unchanged
to the target dataset. Target labels are never used for tuning.

### 1.5 EFC setup

The EFC is a separate benign-only experiment:

- Single-class inverse-Potts model from the `efc` package.
- 100,000 benign training flows, balanced across source datasets.
- 20 quantile bins; `protocol` treated as categorical.
- Missing-value sentinel replaced by training-benign medians before fitting and scoring.
- Threshold at 1% FPR on source validation benign energies; attacks never used.
- Score is the empirical CDF of validation benign energies. It is monotone in
  energy and bounded to `[0, 1]`, but it is not a calibrated probability; Brier
  scores and absolute score values should not be interpreted as probabilities.
- Evaluation cap: 200,000 rows per dataset.
- External: 400,000-row reservoir sample of the 4M 2018 sample.

The package's binary `predict()` path is broken under NumPy 2.x, so energies are
computed through the fitted sub-estimator.

## 2. Experiment index

| ID | Experiment | Model | Train | Evaluation | Artifact |
|---|---|---|---|---|---|
| RF-1 | Chronological | RF, 150 trees | 2017 + UNSW train | 2017 + UNSW test | `runs/20261205-230903_rf_time` |
| RF-2 | Cross-day | RF, 150 trees | 2017 Mon–Wed + UNSW 22 Jan | 2017 Fri + UNSW 18 Feb | `runs/20261205-233503_rf_day` |
| RF-3 | LODO UNSW→2017 | RF, 100 trees | UNSW train+test | 2017 Friday | `runs/20261205-234437_lodo_cic-unsw-nb15_to_cic-ids-2017` |
| RF-4 | LODO 2017→UNSW | RF, 100 trees | 2017 train+test | UNSW 18 Feb | `runs/20261205-235501_lodo_cic-ids-2017_to_cic-unsw-nb15` |
| RF-5 | Adversarial validation | RF, 100 trees | 100k per dataset | held-out origin prediction | `data/processed/adversarial.json` |
| RF-6 | Logistic LODO baseline | Standardized logistic regression | 150k source rows × 5 seeds | target test | `data/processed/baseline_logistic_lodo.json` |
| RF-7 | External 2018 | all 4 RF artifacts | not refitted | 4M 2018 sample | `reports/external-2018/results.json` |
| RF-8 | Feature–label correlation | univariate rank-biserial | 300k/dataset | same datasets | `reports/feature-label/feature-label-correlation.csv` |
| RF-9 | Attack-type correlation | univariate rank-biserial | 500k/dataset | family vs benign | `reports/attack-type/attack-type-correlation.csv` |
| RF-10 | LODO feature ablation | logistic + RF, 5–77 features | 2017 train+test | UNSW 18 Feb | `reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md` |
| RF-11 | Reverse feature ablation | logistic + RF, 5–20 features | 2018 train split | all 2017 | `reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md` |
| RF-12 | Decision-policy benchmark | RF, 100 trees per fold | one capture per fold | the other capture (4 folds) | `reports/decision-policy/summary.md` |
| EFC-1 | Chronological | single-class EFC | 100k benign | 200k/dataset test | `experiments/efc/20261206-181414_efc_time` |
| EFC-2 | Cross-day | single-class EFC | 100k benign | 200k/dataset test | `experiments/efc/20261206-182846_efc_day` |
| EFC-3 | LODO UNSW→2017 | single-class EFC | 100k UNSW benign | 200k 2017 test | `experiments/efc/20261206-182020_efc_day_cic-unsw-nb15_to_cic-ids-2017` |
| EFC-4 | LODO 2017→UNSW | single-class EFC | 100k 2017 benign | 200k UNSW test | `experiments/efc/20261206-182506_efc_day_cic-ids-2017_to_cic-unsw-nb15` |
| EFC-5 | 2017-only chronological | single-class EFC | 100k 2017 benign | 200k 2017 test | `experiments/efc/20261208-182859_efc_time_cic-ids-2017_to_cic-ids-2017` |
| EFC-6 | Mon+Tue → Wed–Fri + Tue attacks | single-class EFC | 100k 2017 benign (15% holdout) | 1.07M flows | `experiments/efc/20261208-193714_efc_time_cic-ids-2017_to_cic-ids-2017_dates_2017-07-03+2017-07-04_to_2017-07-05+2017-07-06+2017-07-07` |

## 3. Random Forest experiments

### RF-1 — Chronological split

Test set: 542,418 flows, 49,123 attacks (9.06%). Validation threshold chosen by
best F1 after isotonic calibration: **0.4645**. Train rows: 2,531,266; fit time:
1,764 s.

| Metric | Value |
|---|---:|
| Precision | 0.869 |
| Recall | 0.933 |
| F1 | 0.900 |
| False-positive rate | 1.40% |
| ROC-AUC | 0.9970 |
| PR-AUC | 0.9673 |
| Brier score | 0.0130 |
| Accuracy | 0.9812 |

Threshold sensitivity on the same test set:

| Threshold source | Threshold | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Validation best F1 | 0.4645 | 0.869 | 0.933 | 0.900 | 1.40% |
| Fixed 0.5 | 0.5000 | 0.891 | 0.913 | 0.902 | 1.12% |
| Validation 1% FPR | 0.5411 | 0.928 | 0.871 | 0.898 | 0.68% |
| Validation 0.1% FPR | 0.8201 | 0.975 | 0.786 | 0.870 | 0.20% |

Per dataset at the selected threshold:

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 256,924 | 30,378 | 0.998 | 0.993 | 0.995 | 0.03% | 0.9995 |
| CIC-UNSW-NB15 | 285,494 | 18,745 | 0.697 | 0.835 | 0.760 | 2.56% | 0.9877 |

Per attack family:

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| DDoS | 30,194 | 0.999 | 0.999 |
| Exploits | 7,603 | 0.906 | 0.817 |
| Fuzzers | 5,395 | 0.731 | 0.584 |
| Reconnaissance | 2,966 | 0.851 | 0.754 |
| Generic | 1,083 | 0.916 | 0.807 |
| DoS | 1,047 | 0.853 | 0.755 |
| Shellcode | 380 | 0.737 | 0.612 |
| Botnet - Attempted | 171 | 0.035 | 0.040 |
| Backdoor | 110 | 0.782 | 0.656 |
| Analysis | 107 | 0.103 | 0.402 |
| Worms | 54 | 0.889 | 0.751 |
| Heartbleed | 11 | 0.000 | 0.035 |

Benign false-positive rates: 0.03% on 2017, 2.56% on UNSW. The weak families are
rare in the training data and are dominated by recalled attack rows; their
per-family estimates are noisy.

Top features: `fwd_init_win_bytes` (0.104), `bwd_packet_length_mean` (0.083),
`bwd_packet_length_std` (0.072), `bwd_segment_size_avg` (0.061),
`packet_length_std` (0.057). Source: `runs/20261205-230903_rf_time`.

### RF-2 — Cross-day split

Test set: 1,031,710 flows, 147,145 attacks (14.26%). Validation threshold:
**0.3356**. Train rows: 2,049,578; fit time: 1,484 s.

| Metric | Value |
|---|---:|
| Precision | 0.718 |
| Recall | 0.994 |
| F1 | 0.834 |
| False-positive rate | 6.49% |
| ROC-AUC | 0.9654 |
| PR-AUC | 0.7541 |
| Brier score | 0.0586 |
| Accuracy | 0.9435 |

Threshold sensitivity on the same test set:

| Threshold source | Threshold | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Validation best F1 | 0.3356 | 0.718 | 0.994 | 0.834 | 6.49% |
| Fixed 0.5 | 0.5000 | 0.793 | 0.194 | 0.311 | 0.84% |
| Validation 1% FPR | 0.4413 | 0.779 | 0.200 | 0.319 | 0.95% |
| Validation 0.1% FPR | 0.8660 | 0.961 | 0.080 | 0.148 | 0.05% |

The aggregate F1 hides a threshold cliff: Friday DDoS/Portscan/Botnet flows sit
just above the selected threshold but below 0.5, so the fixed-0.5 operating point
collapses Friday recall.

Per dataset at the selected threshold:

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 346,315 | 98,635 | 0.976 | 0.991 | 0.984 | 0.96% | 0.9948 |
| CIC-UNSW-NB15 | 685,395 | 48,510 | 0.469 | 1.000 | 0.638 | 8.63% | 0.9834 |

Per attack family:

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| DDoS | 95,144 | 1.000 | 0.361 |
| Exploits | 19,050 | 1.000 | 0.678 |
| Fuzzers | 15,053 | 1.000 | 0.509 |
| Reconnaissance | 7,420 | 1.000 | 0.673 |
| Generic | 2,673 | 1.000 | 0.614 |
| DoS | 2,647 | 0.998 | 0.605 |
| Portscan | 1,572 | 0.996 | 0.360 |
| Botnet - Attempted | 1,183 | 0.856 | 0.309 |
| Shellcode | 961 | 1.000 | 0.537 |
| Botnet | 736 | 0.058 | 0.033 |
| Backdoor | 290 | 1.000 | 0.486 |
| Analysis | 279 | 1.000 | 0.379 |
| Worms | 137 | 1.000 | 0.638 |

The main weakness is false positives on UNSW benign traffic (8.63%), not missed
attacks. `Botnet` is the one family with low recall. Source:
`runs/20261205-233503_rf_day`.

### RF-3 — LODO UNSW→2017

Train on UNSW train+test (1,628,363 rows), calibrate/threshold on UNSW
validation (274,927 rows), evaluate all CIC-IDS2017 Friday traffic (346,315
flows, 98,635 attacks). Threshold: **0.3846**.

| Metric | Value |
|---|---:|
| Precision | 0.000 |
| Recall | 0.000 |
| F1 | 0.000 |
| False-positive rate | 2.02% |
| ROC-AUC | 0.4920 |
| PR-AUC | 0.3205 |
| Brier score | 0.2798 |
| Accuracy | 0.7008 |

Per family:

| Family | Rows | Recall |
|---|---:|---:|
| DDoS | 95,144 | 0.000 |
| Portscan | 1,572 | 0.000 |
| Botnet - Attempted | 1,183 | 0.000 |
| Botnet | 736 | 0.000 |

Every Friday attack family is missed at the source threshold, while 2.02% of
2017 benign flows are flagged. AUC below 0.5 means the scores are
anti-correlated with the target labels. Source:
`runs/20261205-234437_lodo_cic-unsw-nb15_to_cic-ids-2017`.

### RF-4 — LODO 2017→UNSW

Train on CIC-IDS2017 train+test (1,452,925 rows), calibrate/threshold on 2017
validation (259,882 rows), evaluate UNSW 18 Feb (685,395 flows, 48,510 attacks).
Threshold: **0.5000**.

| Metric | Value |
|---|---:|
| Precision | 0.047 |
| Recall | 0.413 |
| F1 | 0.085 |
| False-positive rate | 63.34% |
| ROC-AUC | 0.3997 |
| PR-AUC | 0.0606 |
| Brier score | 0.3311 |
| Accuracy | 0.3699 |

Per family:

| Family | Rows | Recall | Mean probability |
|---|---:|---:|---:|
| Exploits | 19,050 | 0.523 | 0.451 |
| Fuzzers | 15,053 | 0.367 | 0.380 |
| Reconnaissance | 7,420 | 0.183 | 0.289 |
| Generic | 2,673 | 0.406 | 0.366 |
| DoS | 2,647 | 0.551 | 0.469 |
| Shellcode | 961 | 0.291 | 0.340 |
| Backdoor | 290 | 0.503 | 0.447 |
| Analysis | 279 | 0.566 | 0.451 |
| Worms | 137 | 0.526 | 0.451 |

The model flags 63.34% of UNSW benign flows. Recall is therefore not useful:
precision is 0.047 and F1 is 0.085. Source:
`runs/20261205-235501_lodo_cic-ids-2017_to_cic-unsw-nb15`.

### RF-5 — Adversarial validation

A 100-tree Random Forest predicts dataset origin from the same 77 features,
using 100,000 flows per dataset.

| Metric | Value |
|---|---:|
| Rows | 200,000 |
| Origin ROC-AUC | 1.0000 |
| Origin accuracy | 0.99985 |

Top origin features:

| Feature | Importance |
|---|---:|
| `bwd_init_win_bytes` | 0.143 |
| `subflow_bwd_bytes` | 0.136 |
| `subflow_fwd_bytes` | 0.103 |
| `bwd_packet_per_bulk_avg` | 0.057 |
| `syn_flag_count` | 0.050 |
| `bwd_bulk_rate_avg` | 0.046 |
| `bwd_bytes_per_bulk_avg` | 0.040 |
| `bwd_psh_flags` | 0.029 |
| `flow_packets_per_s` | 0.028 |
| `fwd_seg_size_min` | 0.024 |

Dataset origin is essentially perfectly predictable before seeing any label.
This is the direct explanation for the LODO failure: the inputs encode the
environment, so a model trained in one environment learns environment-specific
shortcuts. Source: `data/processed/adversarial.json`.

### RF-6 — Logistic LODO baseline

A standardized logistic-regression baseline is repeated over five 150,000-row
source samples to test whether anti-generalisation is specific to the Random
Forest.

| Target | ROC-AUC mean ± std | ROC-AUC range | PR-AUC mean | F1 mean | FPR mean |
|---|---:|---:|---:|---:|---:|
| CIC-IDS2017 (train on UNSW) | 0.507 ± 0.123 | 0.349–0.655 | 0.290 | 0.225 | 21.21% |
| CIC-UNSW-NB15 (train on 2017) | 0.593 ± 0.028 | 0.546–0.619 | 0.092 | 0.037 | 10.43% |

The linear model is also near random and unstable, especially for UNSW→2017.
Anti-generalisation is therefore not a property of the Random Forest alone.
Source: `data/processed/baseline_logistic_lodo.json`.

### RF-7 — External CSE-CIC-IDS2018

Evaluation sample: 4,000,000 rows from 10 files, 400,000 reservoir-sampled rows
per file, 221,769 attacks (5.54%), dates 2018-02-14 to 2018-03-03. File
composition is balanced by sampling; this is not the natural attack prevalence of
the raw dataset.

At each model's own validation threshold:

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rf_time` | 0.464 | 0.899 | 0.109 | 0.194 | 0.07% | 0.7467 | 0.2760 |
| `rf_day` | 0.336 | 0.256 | 0.354 | 0.297 | 6.02% | 0.6538 | 0.1401 |
| LODO UNSW→2017 | 0.385 | 0.000 | 0.000 | 0.000 | 0.00% | 0.3284 | 0.0431 |
| LODO 2017→UNSW | 0.500 | 0.417 | 0.359 | 0.386 | 2.94% | 0.7013 | 0.2678 |

At 1% FPR re-fitted on 2018 (oracle threshold, labels used only for this
upper-bound view):

| Model | Threshold | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| `rf_time` | 0.098 | 0.618 | 0.199 | 0.301 | 0.72% |
| `rf_day` | 0.373 | 0.518 | 0.003 | 0.005 | 0.01% |
| LODO UNSW→2017 | 0.132 | 0.008 | 0.001 | 0.001 | 0.57% |
| LODO 2017→UNSW | 0.714 | 0.653 | 0.196 | 0.302 | 0.61% |

Per-file ROC-AUC for all four artifacts:

| File | rf_time | rf_day | LODO UNSW→2017 | LODO 2017→UNSW |
|---|---:|---:|---:|---:|
| Botnet 2018-03-02 | 0.931 | 0.667 | 0.087 | 0.988 |
| Bruteforce 2018-02-14 | 0.989 | 0.973 | 0.155 | 0.993 |
| DDoS1 2018-02-20 | 0.996 | 0.971 | 0.623 | 0.996 |
| DDoS2 2018-02-21 | 0.865 | 0.791 | 0.362 | 0.840 |
| DoS1 2018-02-15 | 0.973 | 0.968 | 0.490 | 0.919 |
| DoS2 2018-02-16 | 0.568 | 0.444 | 0.323 | 0.472 |
| Infil1 2018-02-28 | 0.983 | 0.951 | 0.134 | 0.984 |
| Infil2 2018-03-01 | 0.984 | 0.953 | 0.125 | 0.987 |
| Web1 2018-02-22 | 0.759 | 0.599 | 0.681 | 0.757 |
| Web2 2018-02-23 | 0.860 | 0.678 | 0.635 | 0.792 |

Per-label results for the headline `rf_time` artifact at its own threshold:

| Label | Rows | Mean probability | Recall / alarm rate |
|---|---:|---:|---:|
| BENIGN | 3,778,231 | 0.012 | 0.07% FPR |
| DoS Hulk | 97,703 | 0.003 | 0.000 |
| DDoS-HOIC | 62,284 | 0.040 | 0.000 |
| DDoS-LOIC-HTTP | 19,028 | 0.376 | 0.000 |
| FTP-BruteForce - Attempted | 18,857 | 0.617 | 1.000 |
| Botnet Ares | 9,128 | 0.050 | 0.000 |
| SSH-BruteForce | 6,315 | 0.061 | 0.000 |
| Infiltration - NMAP Portscan | 5,440 | 0.645 | 0.849 |
| DoS GoldenEye | 1,641 | 0.120 | 0.000 |
| DoS Slowloris | 621 | 0.736 | 0.966 |
| DoS GoldenEye - Attempted | 335 | 0.036 | 0.000 |

The ranking is good for brute force, infiltration and portscan (AUC 0.98–0.99)
and poor for the 2018 flood families. DoS Hulk and DDoS-HOIC receive mean
probabilities below benign traffic, so the 2018 flood mix is the dominant
failure. Sources: `reports/external-2018/summary.md`,
`reports/external-2018/results.json`.

### RF-8 — Feature–malicious label correlation

Univariate association between each feature and the binary malicious label,
computed separately on 300,000-row reservoirs of CIC-IDS2017, CIC-UNSW-NB15 and
the 4M CSE-CIC-IDS2018 sample. Effect size is the rank-biserial correlation
(`2·AUC−1`); Spearman's rho is a cross-check. The `-999` sentinel is treated as
missing. Source: `scripts/plot_feature_label_correlation.py`.

**24 of 77 features reverse sign between CIC-IDS2017 and CIC-UNSW-NB15.** The
largest reversals are the backward packet-length block:

| Feature | 2017 | UNSW | 2018 |
|---|---:|---:|---:|
| `bwd_packet_length_std` | +0.889 | −0.510 | +0.397 |
| `bwd_packet_length_mean` | +0.816 | −0.556 | +0.240 |
| `bwd_segment_size_avg` | +0.816 | −0.556 | +0.240 |
| `bwd_packet_length_max` | +0.829 | −0.538 | +0.178 |
| `total_length_of_bwd_packets` | +0.731 | −0.599 | +0.165 |
| `fwd_seg_size_min` | +0.579 | −0.689 | +0.745 |
| `packet_length_std` | +0.852 | −0.350 | +0.297 |
| `packet_length_mean` | +0.808 | −0.340 | +0.137 |

The stable associations are much smaller: `fwd_init_win_bytes` (+0.631, +0.800,
+0.891), `bwd_init_win_bytes` (+0.516, +0.558, +0.387) and `fin_flag_count`
(+0.396, +0.348, +0.654). In other words, the single strongest portable feature
is initial-window size; the packet-length block points the opposite way in the
two captures. This is consistent with the attack-mix difference: 2017 is
DDoS-dominated with large packets, while UNSW is Exploits/Fuzzers-dominated
with small packets relative to benign.

Outputs: `reports/feature-label/feature-label-correlation.md`,
`reports/feature-label/feature-label-correlation.csv` and
`reports/feature-label/figures/`.

### RF-9 — Attack-type correlation

Each canonical attack family is compared with benign traffic only, using a
500,000-row reservoir per dataset, a 200,000-row benign sample and up to 100,000
attacks per family. Families with fewer than 50 attacks in the sample are
reported but excluded from the statistics. Raw labels are collapsed into
families (e.g. `DoS Hulk`, `DoS GoldenEye` and `DoS Slowloris` → `DoS`;
`FTP-Patator` and `SSH-BruteForce` → `Brute Force`). The full mapping is in
`reports/attack-type/attack-type-label-map.csv`.

| Dataset | Included families | Excluded families |
|---|---|---|
| CIC-IDS2017 | DoS, DDoS, Brute Force, Portscan, Web Attack, Botnet | Infiltration, Heartbleed |
| CIC-UNSW-NB15 | Exploits, Fuzzers, Reconnaissance, Generic, DoS, Shellcode, Backdoor, Analysis, Worms | — |
| CSE-CIC-IDS2018 | DoS, DDoS, Brute Force, Botnet, Portscan | Infiltration, Web Attack |

The family signatures are not interchangeable:

- **DoS** — the packet-length block is positive in 2017 and 2018
  (`bwd_packet_length_std` +0.92 and +0.51) but negative in UNSW (−0.37).
  `fwd_seg_size_min` runs +0.63 / −0.69 / +0.98, i.e. UNSW is the outlier.
  `fwd_init_win_bytes` remains stable (+0.74 / +0.76 / +0.98).
- **DDoS** — the signature is consistent across 2017 and 2018, just weaker:
  `bwd_packet_length_std` +1.00 and +0.56.
- **Portscan** — highly stable across 2017 and 2018: negative packet-length
  correlations (`fwd_packet_length_mean` −0.90 / −0.89) and positive
  `fwd_seg_size_min` (+0.68 / +0.91).
- **Brute Force** — stable `fwd_seg_size_min` (+0.85 / +0.99) and
  `fwd_init_win_bytes` (+0.76 / +0.98), but the timing/rate features reverse
  (`flow_duration` +0.58 / −0.73).
- **Botnet** — `subflow_bwd_bytes` is stable and negative (−0.90 / −0.77), while
  `fwd_packet_length_mean` reverses (−0.64 / +0.38).

The binary correlation in RF-8 therefore hides the real structure: the failure
is family-specific conditional shift. Portscan and DDoS are portable; UNSW DoS
is the clearest outlier. Outputs: `reports/attack-type/attack-type-correlation.md`,
`reports/attack-type/attack-type-correlation.csv` and `reports/attack-type/figures/`.

### RF-10 — LODO feature-subset ablation (2017 → UNSW)

The first diagnostic from the feature-selection discussion. Train on 2017
day-split train+test (1,452,925 rows), calibrate and select the threshold on the
2017 validation day (259,882 rows), evaluate UNSW 18 Feb (685,395 rows, 48,510
attacks). Logistic models use a 300,000-row source sample; RF uses 100 trees and
all source rows. Target labels are never used for fitting or threshold
selection; `stable5` and `stable9` are oracle feature sets, while
`source_stable*` uses 2017 labels only.

| Feature set | Model | Features | ROC-AUC | PR-AUC | F1 | Recall | FPR |
|---|---|---:|---:|---:|---:|---:|---:|
| `source_stable5` | logistic | 5 | 0.7109 | 0.4460 | 0.648 | 0.672 | 3.05% |
| `stable5` | logistic | 5 | 0.7084 | 0.1398 | 0.000 | 0.000 | 0.28% |
| `stable5` | RF | 5 | 0.6871 | 0.1265 | 0.000 | 0.000 | 2.29% |
| `drop_reversed` | logistic | 53 | 0.6560 | 0.1179 | 0.058 | 0.049 | 5.06% |
| `full` | logistic | 77 | 0.6054 | 0.0931 | 0.049 | 0.056 | 9.27% |
| `full` | RF | 77 | 0.3997 | 0.0606 | 0.085 | 0.413 | 63.34% |

The source-only 5-feature set is `syn_flag_count`, `bwd_packet_length_min`,
`protocol`, `fwd_seg_size_min` and `packet_length_min`. It is stable across
seeds 42–44 (AUC 0.7107–0.7109, F1 0.639–0.648). The gain is real at a **~3%
FPR** operating point, but the ROC curve has a cliff between ~0.03% and ~3%
FPR: recall at a strict 1% target FPR is 0.000. The 10–20 feature sets are worse
than the 5-feature set, so the “shared 10–15 features” hypothesis is not
supported by this fold.

Outputs: `reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md`,
`reports/lodo-feature-ablation/figures/auc_by_feature_set.png` and
`experiments/lodo-feature-ablation/2017_to_unsw.json` (git-ignored).

### RF-11 — Reverse-direction feature ablation (2018 → 2017)

Train on the 4M CSE-CIC-IDS2018 sample, calibrate and select the threshold on a
stratified 20% 2018 holdout, and evaluate on 1,710,590 CIC-IDS2017 flows
(289,481 attacks). The target starts at 1,712,807 flows; 2,217 flows (68
attacks, 2,149 benign) whose canonical flow-feature hash also appears in 2018
are removed before evaluation. Exact duplicates are removed from 2018 before splitting:
4,000,000 raw rows collapse to 3,169,331 rows (830,664 duplicate rows and 5
conflicting duplicate groups). Feature subsets use the top absolute
rank-biserial correlations computed on a 300,000-row sample of the 2018 train
split only. Logistic models use 300,000 rows; RF uses 1,000,000 rows and 100
trees. `top20_pruned` applies the same ranking but skips a feature when its
absolute Spearman correlation with an already selected feature exceeds 0.95.

| Feature set | Model | Features | ROC-AUC | PR-AUC | F1 | Recall | FPR | Recall @ 1% target FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `top20_pruned` | RF | 20 | 0.9463 | 0.6839 | 0.030 | 0.015 | 0.06% | 0.016 |
| `top15` | logistic | 15 | 0.9021 | 0.5530 | 0.605 | 0.701 | 12.55% | 0.033 |
| `top10` | logistic | 10 | 0.8738 | 0.4599 | 0.548 | 0.629 | 13.57% | 0.000 |
| `top10` | RF | 10 | 0.8659 | 0.5249 | 0.033 | 0.018 | 1.89% | 0.008 |
| `top15` | RF | 15 | 0.8648 | 0.5439 | 0.021 | 0.011 | 0.89% | 0.012 |
| `top20` | RF | 20 | 0.8633 | 0.4907 | 0.017 | 0.008 | 0.01% | 0.009 |
| `top5` | RF | 5 | 0.8062 | 0.3563 | 0.029 | 0.017 | 2.64% | 0.000 |
| `top5` | logistic | 5 | 0.7726 | 0.3103 | 0.059 | 0.051 | 13.68% | 0.000 |
| `top20` | logistic | 20 | 0.6442 | 0.3671 | 0.402 | 0.311 | 4.84% | 0.009 |
| `top20_pruned` | logistic | 20 | 0.6271 | 0.3235 | 0.373 | 0.364 | 11.99% | 0.012 |

The best ranking model is the 20-feature pruned RF (ROC-AUC 0.946, PR-AUC
0.684), but its source-F1 threshold gives F1 0.030 and 1.5% recall. At a 1%
target-FPR budget it reaches only 1.6% recall, so aggregate AUC hides a
low-FPR cliff. The best F1 is the 15-feature logistic set (0.605), but its
source-F1 operating point is 12.5% FPR. Adding the next five ranked features
collapses logistic AUC (0.644), and pruning redundant columns does not rescue it
(0.627); the same pruning improves RF from 0.863 to 0.946, so the tree and
linear models respond differently to redundant and sign-flipped columns.
Per-family recall on 2017 is near zero for DoS Hulk, DDoS, GoldenEye and the
Patator families; the best-ranking model detects 71% of Infiltration-Portscan
and 29% of DoS Slowloris at its source threshold. The result mirrors RF-10:
ranking can survive a capture change while the calibrated operating point does
not. A local 1% FPR threshold would have to be estimated from benign traffic,
since target labels are unavailable.

Outputs: `reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md`,
`reports/cross-dataset-ablation/figures/auc_by_feature_set.png` and
`experiments/cross-dataset-ablation/2018_to_2017.json` (git-ignored).

### RF-12 — Decision-policy benchmark across transfer folds

RF-10 and RF-11 show that ranking can survive a capture change while the
operating point does not, but they measure that operating point with a single
global threshold. This experiment holds the scores fixed and varies only the
rule that turns a score into an alarm, on all four capture pairings, to separate
a ranking failure from a decision-policy failure.

Each fold trains one forest on the source (2,535,464 or 1,370,245 or 1,522,632
rows depending on the fold, 300,000-row cap, 100 trees, `top20_pruned` features
from RF-11), fits thresholds on a stratified 20% source validation split, and
scores every target row after deduplicating the target and removing exact
cross-dataset duplicates by hash (2,215 rows for the 2017↔2018 pair). Four rules
are compared at matched false-positive budgets:

| Rule | Threshold source | Uses target labels |
|---|---|---|
| `transported` | source validation benign, applied unchanged | no |
| `transported+isotonic` | same, after source-fitted isotonic calibration | no |
| `global` | target benign, one threshold for all flows | no |
| `per-segment` | target benign, one threshold per destination-port segment | no |
| `oracle` | target attack mass allocates the global budget across segments | yes (upper bound) |

Recall at a 1% target benign budget, with the achieved FPR in brackets:

| Fold | ROC-AUC | PR-AUC | transported | global | per-segment | oracle |
|---|---:|---:|---:|---:|---:|---:|
| 2018→2017 | 0.9287 | 0.5751 | 99.64% (36.07%) | 1.15% (1.00%) | 0.98% (0.97%) | 25.01% (0.99%) |
| 2017→2018 | 0.5624 | 0.0755 | 13.76% (6.06%) | 0.98% (1.00%) | 10.39% (0.97%) | 15.30% (0.75%) |
| 2017→UNSW | 0.5629 | 0.0479 | 73.62% (63.71%) | 0.25% (0.92%) | 10.90% (0.91%) | 10.75% (0.79%) |
| UNSW→2017 | 0.3778 | 0.1269 | 0.00% (0.00%) | 0.00% (1.00%) | 0.18% (0.99%) | 3.62% (1.00%) |

At a 5% budget the picture changes sharply: 2018→2017 reaches 42.64% (global)
and 95.71% (oracle), and UNSW→2017 reaches 47.84% (oracle) at 4.99% FPR, so the
inverted aggregate AUC there does not mean the scores carry no usable ordering
at a looser budget.

Four results matter:

1. **Ranking and policy are separable, and on the best-ranking fold the policy
   is the bottleneck.** 2018→2017 ranks at AUC 0.929 yet a single threshold
   recovers 1.15% of attacks; reallocating the same budget by attack mass
   recovers 25.01%. The detector already separates those attacks.
2. **Equal shares per segment are not a free win.** They beat the single
   threshold on the weak-ranking folds (0.98%→10.39% and 0.25%→10.90%) because
   they stop one benign-heavy segment from setting the threshold for everyone,
   but they *lose* on 2018→2017 (0.98% versus 1.15%) because 94% of attacks sit
   in one port segment that needs more than an equal share.
3. **A transported threshold has no FPR control.** The same rule that is strict
   on the source alarms on 63.71% of 2017 benign flows for the UNSW-trained
   model and recovers nothing at all in the reverse direction. The transported
   row is the absence of an operating point, not a comparable one.
4. **No policy rescues a broken ranking.** On UNSW→2017 the oracle reaches only
   3.62% at a 1% budget, so that fold needs representation work, not thresholds.

A per-segment rule is not a point on the global ROC curve: reallocating a fixed
budget breaks global monotonicity in the score, so the conditional rule can
reach recall that no single threshold attains. "Recall at 1% target FPR" quoted
from one threshold therefore understates what is achievable and should be read
as a property of the threshold, not of the model.

Outputs: `reports/decision-policy/summary.md` and
`experiments/decision-policy/*.json` (git-ignored). Regenerate the report from
the saved JSON without refitting with
`python scripts/diagnose_decision_policy.py --report-only`.

## 4. EFC experiments

The EFC is a benign-only single-class detector. Its threshold is always the 1%
FPR point on **source validation benign** flows. It is a separate experiment;
the RF pipeline and artifacts are untouched. All full tables are in
`reports/efc/summary.md`.

### EFC-1 — Chronological split

Train: 100,000 benign flows. Test: 400,000 flows (200,000 per dataset), 36,677
attacks. Threshold: 0.9900. Fit time: 208 s.

| Metric | Value |
|---|---:|
| Precision | 0.775 |
| Recall | 0.308 |
| F1 | 0.440 |
| False-positive rate | 0.90% |
| ROC-AUC | 0.9125 |
| PR-AUC | 0.6264 |

Per dataset:

| Dataset | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 200,000 | 23,638 | 0.423 | 0.545 | 1.73% | 0.9615 |
| CIC-UNSW-NB15 | 200,000 | 13,039 | 0.098 | 0.176 | 0.13% | 0.8378 |

Per attack family on the test sample:

| Family | Rows | Recall |
|---|---:|---:|
| DDoS | 23,495 | 0.426 |
| Exploits | 5,272 | 0.184 |
| Fuzzers | 3,791 | 0.020 |
| Reconnaissance | 2,055 | 0.000 |
| Generic | 752 | 0.191 |
| DoS | 710 | 0.120 |
| Shellcode | 268 | 0.000 |
| Botnet - Attempted | 134 | 0.000 |
| Analysis | 78 | 0.000 |
| Backdoor | 76 | 0.013 |
| Worms | 37 | 0.081 |
| Heartbleed | 7 | 0.571 |

The EFC is clearly weaker than the supervised RF in-domain and misses most
attacks at 1% FPR. Its recall is concentrated in DDoS and Exploits; fuzzers,
reconnaissance and shellcode are effectively missed. Source:
`experiments/efc/20261206-181414_efc_time`.

### EFC-2 — Cross-day split

Test: 400,000 flows, 70,984 attacks. Threshold: 0.9900. Fit time: 127 s.

| Metric | Value |
|---|---:|
| Precision | 0.910 |
| Recall | 0.411 |
| F1 | 0.567 |
| False-positive rate | 0.87% |
| ROC-AUC | 0.9561 |
| PR-AUC | 0.8374 |

Per dataset:

| Dataset | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 200,000 | 56,872 | 0.483 | 0.632 | 1.80% | 0.9599 |
| CIC-UNSW-NB15 | 200,000 | 14,112 | 0.123 | 0.214 | 0.16% | 0.9139 |

The cross-day EFC ranks better than the chronological EFC (0.956 vs 0.912), but
recall at 1% FPR is still only 0.411 and UNSW recall is 0.123. Source:
`experiments/efc/20261206-182846_efc_day`.

### EFC-3 — LODO UNSW→2017

Train: 100,000 UNSW benign flows; threshold on UNSW validation benign; evaluate
2017 Friday (200,000 flows, 56,872 attacks). Threshold: 0.9900.

| Metric | Value |
|---|---:|
| Precision | 0.209 |
| Recall | 0.326 |
| F1 | 0.254 |
| False-positive rate | 49.09% |
| ROC-AUC | 0.3843 |
| PR-AUC | 0.2201 |

### EFC-4 — LODO 2017→UNSW

Train: 100,000 2017 benign flows; threshold on 2017 validation benign; evaluate
UNSW 18 Feb (200,000 flows, 14,112 attacks). Threshold: 0.9900.

| Metric | Value |
|---|---:|
| Precision | 0.052 |
| Recall | 0.489 |
| F1 | 0.093 |
| False-positive rate | 68.36% |
| ROC-AUC | 0.3777 |
| PR-AUC | 0.0547 |

Both EFC LODO folds are below ROC-AUC 0.5, and the source threshold alarms on
49–68% of target benign flows. A benign-only density model does not solve the
domain-shift problem; it inherits it. Sources:
`experiments/efc/20261206-182020_efc_day_cic-unsw-nb15_to_cic-ids-2017`,
`experiments/efc/20261206-182506_efc_day_cic-ids-2017_to_cic-unsw-nb15`.

### EFC-5 — CIC-IDS2017 only (chronological)

Same chronological protocol as EFC-1, but restricted to CIC-IDS2017: the fit and
the validation set are drawn only from 2017 flows, and the test is the 2017 test
slice. Fit: 100,000 benign. Test: 200,000 flows, 23,638 attacks. Threshold:
0.9900 at 1% validation-benign FPR.

| Metric | Value |
|---|---:|
| Precision | 0.685 |
| Recall | 0.155 |
| F1 | 0.253 |
| False-positive rate | 0.95% |
| ROC-AUC | 0.9465 |
| PR-AUC | 0.6253 |

The 2017 test slice is almost entirely DDoS (23,495 of 23,638 attacks), and the
2017-only model catches 15.6% of it. Botnet-Attempted, Heartbleed and the
single-row Infiltration-Attempted case are missed, while the single SSH-Patator
flow is caught. This is slightly worse
than the combined EFC-1 model on the same 2017 rows (ROC-AUC 0.9615, F1 0.545),
although EFC-1 also ran at a higher 1.73% test FPR because its threshold was
calibrated on a mixed benign reference. Source:
`experiments/efc/20261208-182859_efc_time_cic-ids-2017_to_cic-ids-2017`.

### EFC-6 — Mon/Tue benign → Wed–Fri + Mon/Tue attacks

A date-window protocol with no calendar overlap between fit and test days:

- Fit: 100,000 benign flows sampled from Monday 3 Jul + Tuesday 4 Jul
  (640,275 benign available).
- Calibration: 15% benign holdout of those two days (95,958 flows); 1% FPR
  threshold. The holdout is not in the test set.
- Test: all Wednesday, Thursday and Friday flows plus the attacks from the fit
  days (Tuesday brute force; Monday has none) — 1,072,532 flows, 289,549
  attacks.

| Metric | Value |
|---|---:|
| Precision | 0.848 |
| Recall | 0.155 |
| F1 | 0.262 |
| False-positive rate | 1.03% |
| ROC-AUC | 0.8976 |
| PR-AUC | 0.7113 |

Per test day:

| Date | Day | Rows | Attacks | ROC-AUC | F1 | Recall | FPR |
|---|---|---|---:|---:|---:|---:|---:|
| 2017-07-04 | Tue attacks | 6,972 | 6,972 | n/a | 0.773 | 0.630 | 0.00% |
| 2017-07-05 | Wed (DoS) | 459,363 | 177,067 | 0.8702 | 0.072 | 0.038 | 1.02% |
| 2017-07-06 | Thu (web/infiltration) | 259,882 | 6,875 | 0.5655 | 0.098 | 0.071 | 1.01% |
| 2017-07-07 | Fri (DDoS/Portscan/Botnet) | 346,315 | 98,635 | 0.9634 | 0.495 | 0.337 | 1.07% |

Attack-family recall makes the aggregate failure explicit:

| Family | Flows | Recall |
|---|---:|---:|
| FTP-Patator | 3,972 | 0.994 |
| DoS Slowloris | 3,592 | 0.582 |
| DoS Slowhttptest | 1,730 | 0.399 |
| DoS GoldenEye | 7,567 | 0.389 |
| DDoS | 95,144 | 0.348 |
| Botnet | 736 | 0.200 |
| SSH-Patator | 2,961 | 0.149 |
| Infiltration - Portscan | 4,738 | 0.089 |
| Infiltration | 36 | 0.056 |
| Web Attack - Brute Force - Attempted | 1,292 | 0.046 |
| DoS Hulk | 158,449 | 0.004 |
| Portscan | 1,572 | 0.004 |
| Botnet - Attempted | 1,183 | 0.002 |

The headline AUC/PR-AUC are carried by FTP-Patator and DDoS/Friday, while the
overall recall is dragged down by DoS Hulk (158k flows, 0.4% recall) and
Portscan. Thursday is effectively chance (ROC-AUC 0.565). The date-window EFC
therefore reproduces the same family-dependent weakness as the other EFC
protocols, not a broadly better detector. Source:
`experiments/efc/20261208-193714_efc_time_cic-ids-2017_to_cic-ids-2017_dates_2017-07-03+2017-07-04_to_2017-07-05+2017-07-06+2017-07-07`.

### EFC external CSE-CIC-IDS2018

Each EFC run also scores the 400,000-row 2018 sample.

| Run | AUC | PR-AUC | F1 | Recall | FPR @ source threshold | Recall @ 1% target FPR |
|---|---:|---:|---:|---:|---:|---:|
| EFC chronological | 0.5639 | 0.0598 | 0.039 | 0.047 | 7.79% | 0.007 |
| EFC cross-day | 0.5550 | 0.0587 | 0.048 | 0.059 | 8.15% | 0.010 |
| EFC LODO 2017→UNSW | 0.6307 | 0.0958 | 0.089 | 0.097 | 6.43% | 0.084 |
| EFC LODO UNSW→2017 | 0.4725 | 0.0483 | 0.135 | 0.782 | 57.68% | 0.000 |
| EFC 2017-only chronological | 0.5582 | 0.0821 | 0.090 | 0.091 | 5.53% | 0.082 |
| EFC Mon/Tue → Wed–Fri | 0.6133 | 0.1065 | 0.073 | 0.097 | 9.11% | 0.089 |

Per-file results for the chronological EFC:

| File | Rows | Attacks | ROC-AUC | Recall | FPR |
|---|---:|---:|---:|---:|---:|
| Botnet 2018-03-02 | 39,987 | 891 | 0.645 | 0.003 | 8.45% |
| Bruteforce 2018-02-14 | 40,217 | 1,902 | 0.231 | 0.000 | 7.36% |
| DDoS1 2018-02-20 | 40,137 | 1,965 | 0.920 | 0.508 | 7.95% |
| DDoS2 2018-02-21 | 40,046 | 6,238 | 0.639 | 0.000 | 7.53% |
| DoS1 2018-02-15 | 39,735 | 274 | 0.725 | 0.073 | 7.10% |
| DoS2 2018-02-16 | 40,011 | 10,344 | 0.544 | 0.001 | 7.21% |
| Infil1 2018-02-28 | 40,049 | 269 | 0.217 | 0.007 | 8.09% |
| Infil2 2018-03-01 | 39,881 | 260 | 0.182 | 0.015 | 8.74% |
| Web1 2018-02-22 | 40,084 | 0 | n/a | 0.000 | 7.53% |
| Web2 2018-02-23 | 39,853 | 2 | 0.784 | 0.500 | 7.76% |

The EFC is near chance on 2018. Only DDoS-LOIC-HTTP has meaningful recall
(0.509); Hulk, HOIC, brute force and infiltration are not detected. The 2017-only
LODO model transfers best to 2018 (AUC 0.631 vs 0.564 for the combined model),
and the date-window model reaches 0.613, which suggests mixing domains blurs the
benign density. Source: `reports/efc/summary.md`.

## 5. Cross-experiment comparison

| Setting | RF ROC-AUC | RF F1 | EFC ROC-AUC | EFC F1 |
|---|---:|---:|---:|---:|
| Chronological, combined | 0.9970 | 0.900 | 0.9125 | 0.440 |
| Cross-day, combined | 0.9654 | 0.834 | 0.9561 | 0.567 |
| LODO UNSW→2017 | 0.4920 | 0.000 | 0.3843 | 0.254 |
| LODO 2017→UNSW | 0.3997 | 0.085 | 0.3777 | 0.093 |
| Chronological, CIC-IDS2017 only | — | — | 0.9465 | 0.253 |
| Mon/Tue benign → Wed–Fri + Tue attacks | — | — | 0.8976 | 0.262 |
| 2018 external, chronological model | 0.7467 | 0.194 | 0.5639 | 0.039 |
| 2018 external, cross-day model | 0.6538 | 0.297 | 0.5550 | 0.048 |

### What the experiments establish

1. **In-domain, the supervised RF is the right detector.** At the validation-F1
   threshold it reaches F1 0.900 and ROC-AUC 0.997 on the chronological test,
   and F1 0.834 on the harder cross-day test.
2. **The bottleneck is domain shift, not model capacity.** Every model that
   crosses datasets ranks near or below chance: RF LODO AUC 0.492/0.400,
   logistic LODO 0.507/0.593, EFC LODO 0.384/0.378. Adversarial validation
   predicts dataset origin with AUC 1.0000.
3. **The threshold is not the main LODO failure.** Re-thresholding on the target
   does not fix the ranking: the 2018 oracle-FPR view still gives low recall for
   the flood families, and EFC target-FPR recall is near zero.
4. **Attack mix matters as much as the model.** The 2018 flood families (DoS
   Hulk, DDoS-HOIC) receive lower scores than benign traffic, while brute force,
   infiltration and portscan rank well. A single aggregate AUC hides this.
5. **The EFC is a negative result.** It is worse than the supervised RF even
   in-domain, and it anti-generalises across datasets. It was evaluated and
   rejected as the primary detector; the RF remains the production path.
6. **A linear model does not rescue LODO either.** The logistic baseline is
   near random and unstable, so the problem is not specific to tree ensembles.
7. **The date-window EFC is family-dependent, not uniformly weak.** Fitting only
   on early-week benign and testing the remaining days gives ROC-AUC 0.898 and
   PR-AUC 0.711, but recall at 1% FPR is only 0.155. FTP-Patator (0.994),
   DoS Slowloris (0.582) and DDoS (0.348) rank well, while DoS Hulk (158k flows,
   0.004) and Portscan (0.004) dominate the test set and are missed. Thursday's
   web/infiltration traffic is effectively chance (ROC-AUC 0.565).

### Promising directions not yet implemented

- Few-shot target adaptation: add `k` labelled target flows and measure
  AUC/F1/FPR versus `k`.
- Per-dataset models and per-dataset thresholds instead of one combined model.
  RF-12 shows that re-allocating a fixed budget across traffic segments is worth
  more than either, and that the allocation — not the model — is what a single
  transported threshold gets wrong.
- Domain-invariant or environment-normalised features.
- Target-domain recalibration of the EFC discretiser (diagnostic only; not
  pursued because the negative result is sufficient for this project).
- Picking the segmenter and the per-segment budget policy on local benign data,
  and measuring what a deployment-realistic prior (rather than the RF-12 oracle
  allocation) recovers.

## 6. Artifacts and reproduction

### Run directories

Each `runs/<timestamp>_rf_*` directory contains:

```
model.joblib          forest + isotonic calibrator + feature order + thresholds
config.yaml           resolved configuration for the run
metrics.json          test metrics at the selected threshold
thresholds.json       validation metrics for fixed/F1/1%/0.1% thresholds
eval_thresholds.json  test metrics for each threshold, overall and per dataset
per_group.json        per-dataset and per-original-label results
run.json              run metadata, fit time, train/validation sizes
feature_importance.csv/.png
roc_curve.png, pr_curve.png, calibration.png, confusion_matrix.png
```

EFC run directories under `experiments/efc/<version>/` contain `model.joblib`,
`results.json` and `summary.md`. `experiments/` and `*.joblib` are git-ignored;
the consolidated report is `reports/efc/summary.md` and the per-run Markdown
reports are under `reports/efc/runs/`.

### Data artifacts

| Path | Contents |
|---|---|
| `data/processed/dataset.parquet` | 3,616,097 deduplicated rows with both split columns |
| `data/processed/audit.json` | raw/clean counts, duplicate rates, label counts |
| `data/processed/split_summary.json` | rows/attacks per dataset and split |
| `data/processed/verify_time.json` | split-leakage check, chronological |
| `data/processed/verify_day.json` | split-leakage check, cross-day |
| `data/processed/adversarial.json` | origin classifier AUC/accuracy/top features |
| `data/processed/baseline_logistic_lodo.json` | five-seed logistic LODO results |
| `data/processed/cic-ids-2018-4m.parquet` | 4M-row external sample (git-ignored) |

### Commands

```powershell
# Build and verify the data
python -m src.flowclassifier.cli pipeline --force
python -m src.flowclassifier.cli verify --split both

# Random Forest protocols
python -m src.flowclassifier.cli train --split time
python -m src.flowclassifier.cli train --split day
python -m src.flowclassifier.cli lodo --split day --trees 100

# Diagnostics
python -m src.flowclassifier.cli adversarial
python -m src.flowclassifier.cli baseline --split day
python scripts/plot_feature_label_correlation.py
python scripts/plot_attack_type_correlation.py
python scripts/run_lodo_feature_ablation.py
python scripts/run_cross_dataset_ablation.py

# External 2018
python -m src.flowclassifier.cli sample-external --per-file 400000
python -m src.flowclassifier.cli eval-external `
  --data data/processed/cic-ids-2018-4m.parquet `
  --models runs/20261205-230903_rf_time/model.joblib `
           runs/20261205-233503_rf_day/model.joblib `
           runs/20261205-234437_lodo_cic-unsw-nb15_to_cic-ids-2017/model.joblib `
           runs/20261205-235501_lodo_cic-ids-2017_to_cic-unsw-nb15/model.joblib

# EFC experiment (optional dependency)
python -m src.flowclassifier.cli efc --split time
python -m src.flowclassifier.cli efc --split day
python -m src.flowclassifier.cli efc --split day --train-datasets cic-unsw-nb15 --eval-datasets cic-ids-2017
python -m src.flowclassifier.cli efc --split day --train-datasets cic-ids-2017 --eval-datasets cic-unsw-nb15
python -m src.flowclassifier.cli efc --train-dates 2017-07-03 2017-07-04 --test-dates 2017-07-05 2017-07-06 2017-07-07 --include-train-attacks --val-frac 0.15 --max-eval-rows 0 --train-datasets cic-ids-2017 --eval-datasets cic-ids-2017
python scripts/build_efc_summary.py

# Tests
python -m pytest -q
```

### Test status

`python -m pytest -q` passes 51 tests, including schema validation, data
pipeline, split leakage, scorer behavior, external evaluation, the EFC
experiment, the binary and attack-type correlation diagnostics, the
cross-dataset ablation helpers, and the decision-policy benchmark.

## 7. Limitations and threats to validity

- **Two source datasets, one external dataset.** Results should not be
  generalised to arbitrary networks. CIC-IDS2018 is used only as an external
  check, never for fitting.
- **External sample is balanced by file.** The 4M sample uses 400,000 rows per
  file, so its 5.54% attack prevalence is a sampling artifact, not the natural
  prevalence of CSE-CIC-IDS2018.
- **Temporal splits change family composition.** The last 15% of a file can be
  dominated by whichever attack family occurs last. That is why the cross-day
  and per-family tables are reported alongside the aggregate.
- **Deduplication lowers the headline numbers.** Raw duplicate rates are 18.4%
  (2017) and 46.2% (UNSW). Training and testing on raw data would leak
  identical flows across the split.
- **LODO scores are anti-correlated, not merely weak.** AUC below 0.5 means the
  model's ranking reverses on the target. Flipping the scores only reaches
  ~0.51/0.60, so the problem is not a sign convention.
- **EFC hyperparameters were not swept.** One configuration (20 bins, 100k
  benign rows, 1% FPR) is reported. The negative result is consistent across
  protocols, but a different discretisation could change the magnitude.
- **No few-shot adaptation is implemented.** The experiments measure zero-shot
  transfer only. A small labelled target budget is the natural next experiment.
- **Completed flows only.** CICFlowMeter rows are aggregated flow records; the
  model does not inspect packets or raw payloads.
