# Detecting Network Attacks from Flow Statistics with a Calibrated Random Forest

Draft project report. All numbers are produced by the code in this repository;
run identifiers refer to directories under `runs/`.

## Abstract

We train a binary network-flow classifier that separates benign traffic from
attacks using 76 CICFlowMeter statistics plus the transport protocol. The model
is a 150-tree Random Forest trained on deduplicated flows from CIC-IDS2017 and
CIC-UNSW-NB15. Exact duplicate feature vectors are removed before splitting
(18.4% of CIC-IDS2017 and 46.2% of UNSW are duplicates), and the evaluation uses
a chronological split, a cross-day stress test, and leave-one-dataset-out
(LODO) folds. On the chronological test set the calibrated model reaches
F1 = 0.900, PR-AUC = 0.967 and ROC-AUC = 0.997 at a 1.4% false-positive rate.
Performance is near-perfect on CIC-IDS2017 but noticeably weaker on UNSW
(F1 = 0.760), and LODO exposes severe domain shift: both cross-dataset ROC-AUCs
fall below 0.5, while adversarial validation separates the two datasets with
AUC 1.0000. The final artifact is 11 MB and is exposed through a small
`FlowScorer` interface for near-real-time scoring of completed flows.

A separate benign-only Energy-based Flow Classifier (EFC) experiment provides an
open-set comparison. It reaches ROC-AUC 0.912 on the chronological test but only
0.47–0.63 on CSE-CIC-IDS2018, and both LODO folds fall below 0.5, so its energy
ranking does not survive a change of network environment either.

The complete experiment log, including every protocol, threshold sensitivity
table, per-family breakdown and external run, is in
[`EXPERIMENTS.md`](EXPERIMENTS.md).

## 1. Introduction

Network intrusion detection systems often operate on flow records rather than
raw packets: a flow exporter aggregates packets into bidirectional flows and
computes statistics such as duration, packet-size distribution and inter-arrival
times. The task here is to label each completed flow as benign or attack.

The project has two practical goals:

1. Build a leakage-safe, reproducible binary classifier from public IDS data.
2. Expose a calibrated probability that can be fused with a separate text
   classifier in a larger detection pipeline.

A Random Forest was chosen over gradient boosting because it is robust to
feature scaling, handles mixed feature distributions well, trains comfortably on
a few million rows, and produces a compact artifact that is cheap to score.
Calibration and a frozen operating threshold are added because the fusion layer
needs comparable probabilities, not just ranks.

## 2. Data

### 2.1 Sources

| Dataset | Raw rows | Unique rows | Benign | Attack | Duplicate rate | Dates |
|---|---:|---:|---:|---:|---:|---|
| CIC-IDS2017 | 2,099,976 | 1,712,807 | 1,423,258 | 289,549 | 18.4% | 3–7 Jul 2017 |
| CIC-UNSW-NB15 (`CICFlowMeter.csv`) | 3,540,241 | 1,903,290 | 1,823,243 | 80,047 | 46.2% | 22 Jan, 17–18 Feb 2015 |
| **Combined** | **5,640,217** | **3,616,097** | **3,246,501** | **369,596** | | |

Both sources were generated with CICFlowMeter and share the same feature names,
which allows a single schema without feature renaming heuristics. The model uses
76 numeric flow statistics plus `Protocol` (77 features). Identifiers, IP
addresses, ports, timestamps and the raw label are kept as metadata only and are
never used as features.

CIC-DDoS2019 and CSE-CIC-IDS2018 are present under `data/raw` but were excluded:
2018 is 63M rows and heavily benign, while 2019 is 70M rows and almost entirely
DDoS traffic. Restricting the study to 2017 + UNSW keeps training and iteration
practical while retaining a diverse set of attack families (DoS, DDoS, brute
force, web attacks, infiltration, port scanning, botnet, fuzzers, exploits,
reconnaissance, shellcode, backdoor, worms).

### 2.2 Labels

The target is binary:

- `BENIGN` / `Benign` / `0` → 0
- every other label → 1

CIC-IDS2017 `- Attempted` variants are treated as attacks. The original label is
retained for per-family reporting. No sample weighting is applied at the label
level; instead the forest uses `class_weight="balanced_subsample"` because the
deduplicated data is roughly 90% benign.

### 2.3 Deduplication

Duplicate feature vectors are a serious leakage source in these datasets.
Deduplication is performed on a hash of the 77 model features before any split.
Duplicate groups whose members disagree on the binary label are dropped
(757 groups in 2017, 708 in UNSW). After deduplication:

- 387,169 CIC-IDS2017 rows and 1,636,951 UNSW rows were removed.
- No feature hash occurs in more than one dataset.
- `verify_splits` asserts that no feature hash occurs in more than one split for
  either the chronological or the cross-day protocol.

Without this step, nearly identical rows would appear in both training and test,
and every metric would be optimistic.

### 2.4 Feature preprocessing

1. Cast the selected columns to numeric, coercing malformed values.
2. Replace `+inf` and `-inf` with `NaN`.
3. Fill missing values with the sentinel `-999.0`.
4. Cast to `float32`.

The sentinel is explicit rather than relying on scikit-learn's NaN handling, so
inference is version-independent. `-1` is not used because some CICFlowMeter
features legitimately take the value `-1` (e.g. initial window sizes).

## 3. Method

### 3.1 Model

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

`max_leaf_nodes` bounds the artifact size (about 11 MB compressed).
`min_samples_leaf=50` avoids leaves fitted to a handful of flows.
The final fit on 2.53M rows took 29.4 minutes on the 16-core test machine.

### 3.2 Calibration and threshold

Random Forest probabilities are not calibrated out of the box. An isotonic
regressor is fitted on the validation split (capped at 200,000 rows) and applied
to all later probabilities. The operating threshold is selected on validation
by best F1. The following table is also reported for each run:

- fixed threshold 0.5
- best F1
- threshold at 1% FPR
- threshold at 0.1% FPR

The threshold is chosen once on validation and never tuned on test.

### 3.3 Evaluation protocols

**Chronological split.** Within each source file, rows are sorted by timestamp
and split 70/15/15. This tests temporal drift and keeps the process close to a
deployment where the model is trained on the past and scored on the future.

**Cross-day split.** CIC-IDS2017 trains on 3–5 July, validates on 6 July and
tests on 7 July (Friday). Friday contains Portscan, DDoS and Botnet traffic that
is absent from the training days, which measures detection of unseen attack
families. UNSW trains on 22 January, validates on 17 February and tests on
18 February.

**Leave-one-dataset-out.** For each target dataset, the model is trained on the
other dataset's train and test portions, calibrated on the other dataset's
validation portion, and scored on the target's test portion. The threshold is
selected on the source validation set and applied unchanged to the target.
ROC-AUC and PR-AUC are emphasised because the operating point is not adapted to
the target domain.

**Adversarial validation.** A Random Forest is trained to predict dataset
origin from the 77 flow features. A high AUC means the two sources occupy
different regions of feature space, which explains poor cross-dataset
generalisation.

## 4. Results

### 4.1 Chronological split (headline model)

Test set: 542,418 flows, 49,123 attacks (9.1%).

| Metric | Value |
|---|---:|
| Threshold (best validation F1) | 0.464 |
| Precision | 0.869 |
| Recall / TPR | 0.933 |
| F1 | 0.900 |
| False-positive rate | 1.40% |
| ROC-AUC | 0.9970 |
| PR-AUC | 0.9673 |
| Brier score | 0.0130 |

Operating points, evaluated on test (thresholds themselves were selected on
validation):

| Operating point | Threshold | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Fixed 0.5 | 0.500 | 0.891 | 0.913 | 0.902 | 1.11% |
| Best F1 | 0.464 | 0.869 | 0.933 | 0.900 | 1.40% |
| 1% FPR | 0.541 | 0.928 | 0.871 | 0.898 | 0.68% |
| 0.1% FPR | 0.820 | 0.975 | 0.786 | 0.870 | 0.20% |

The 1% and 0.1% thresholds are selected on validation and land below their
nominal target FPR on test; this is expected with finite validation data.

Per dataset at the F1 threshold:

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 256,924 | 30,378 | 0.998 | 0.993 | 0.995 | 0.03% |
| CIC-UNSW-NB15 | 285,494 | 18,745 | 0.697 | 0.835 | 0.760 | 2.56% |

Per-dataset behaviour across operating points:

| Threshold | 2017 F1 | 2017 FPR | UNSW F1 | UNSW FPR | UNSW recall |
|---|---:|---:|---:|---:|---:|
| 0.464 (F1) | 0.995 | 0.03% | 0.760 | 2.56% | 0.835 |
| 0.541 (1% FPR) | 0.995 | 0.02% | 0.729 | 1.23% | 0.673 |
| 0.820 (0.1% FPR) | 0.995 | 0.01% | 0.601 | 0.35% | 0.451 |

The combined score hides a clear asymmetry: the model is essentially perfect on
the 2017 test slice but flags 2.6% of UNSW benign flows at the F1 threshold.
Tightening the threshold reduces UNSW false positives but costs a large fraction
of UNSW recall. This is the central trade-off for deployment.

Per-family recall on the chronological test set (selected):

| Family | Test rows | Recall |
|---|---:|---:|
| DDoS | 30,194 | 0.999 |
| Generic | 1,083 | 0.916 |
| Exploits | 7,603 | 0.906 |
| Worms | 54 | 0.889 |
| DoS | 1,047 | 0.853 |
| Reconnaissance | 2,966 | 0.851 |
| Backdoor | 110 | 0.782 |
| Shellcode | 380 | 0.737 |
| Fuzzers | 5,395 | 0.731 |
| Analysis | 107 | 0.103 |
| Botnet - Attempted | 171 | 0.035 |
| Heartbleed | 11 | 0.000 |

Small families have very high variance. `Analysis`, `Botnet - Attempted` and
`Heartbleed` are rare and are detected poorly at the F1 threshold; a deployment
focused on those families would need class-specific thresholds or more training
examples.

### 4.2 Cross-day stress test

Test set: 1,031,710 flows, 147,145 attacks (14.3%). The threshold is still the
one chosen on the validation days, so this section measures both unseen attack
families and threshold transfer.

| Metric | Value |
|---|---:|
| Validation threshold (best F1) | 0.336 |
| Precision | 0.718 |
| Recall | 0.994 |
| F1 | 0.834 |
| False-positive rate | 6.49% |
| ROC-AUC | 0.9654 |
| PR-AUC | 0.7541 |
| Brier score | 0.0586 |

Per dataset:

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 (Friday) | 346,315 | 98,635 | 0.976 | 0.991 | 0.984 | 0.96% |
| CIC-UNSW-NB15 (18 Feb) | 685,395 | 48,510 | 0.469 | 1.000 | 0.638 | 8.63% |

The aggregate F1 looks respectable, but it hides a severe operating-point
problem. At the validation threshold, UNSW recall is essentially perfect and its
false-positive rate is 8.6%. If the threshold is raised to 0.5, 2017 recall
collapses to zero while UNSW F1 becomes 0.675 at a 1.16% FPR:

| Test threshold | 2017 recall | 2017 F1 | UNSW recall | UNSW F1 | UNSW FPR |
|---:|---:|---:|---:|---:|---:|
| 0.336 (validation F1) | 0.991 | 0.984 | 1.000 | 0.638 | 8.63% |
| 0.441 (validation 1% FPR) | 0.000 | 0.000 | 0.608 | 0.683 | 1.31% |
| 0.500 (fixed) | 0.000 | 0.000 | 0.587 | 0.675 | 1.16% |
| 0.866 (validation 0.1% FPR) | 0.000 | 0.000 | 0.243 | 0.388 | 0.08% |

The cliff is caused by isotonic calibration. On Friday, DDoS, Portscan and
attempted-Botnet flows all receive the same calibrated probability, 0.361, just
above the validation threshold of 0.336; Botnet flows receive 0.011. Raising the
threshold above 0.361 removes every Friday detection at once. The model still
ranks Friday attacks well (2017 ROC-AUC 0.995), but the probability scale
learned on Thursday does not transfer to Friday. This is the clearest argument
in the study for re-calibrating on local traffic before deployment.

Per-family recall on the cross-day test at the validation threshold:

| Family | Test rows | Recall |
|---|---:|---:|
| DDoS | 95,144 | 1.000 |
| Exploits | 19,050 | 1.000 |
| Fuzzers | 15,053 | 1.000 |
| Reconnaissance | 7,420 | 1.000 |
| Shellcode | 961 | 1.000 |
| Analysis | 279 | 1.000 |
| Portscan | 1,572 | 0.996 |
| DoS | 2,647 | 0.998 |
| Botnet - Attempted | 1,183 | 0.856 |
| Botnet | 736 | 0.058 |

Friday is the interesting case: DDoS and Portscan are detected almost
perfectly, while established Botnet flows are missed because they sit at a much
lower calibrated probability.

### 4.3 Leave-one-dataset-out

Both folds use 100 trees (the headline model uses 150) to keep the experiment
tractable. The threshold is selected on the source validation day and applied
unchanged to the target.

| Train on | Test on | Rows | Attacks | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| UNSW | CIC-IDS2017 Friday | 346,315 | 98,635 | 0.385 | 0.000 | 0.000 | 0.000 | 2.02% | 0.492 | 0.321 |
| CIC-IDS2017 | UNSW 18 Feb | 685,395 | 48,510 | 0.500 | 0.047 | 0.413 | 0.085 | 63.34% | 0.400 | 0.061 |

The most important result in this study is that **both LODO ROC-AUCs are below
0.5**. The model is not merely worse than in-distribution; it is worse than
random on the target domain. This is anti-generalisation, not ordinary
overfitting: the Random Forest learns discriminative directions that reverse
between the two environments.

Single-feature AUCs make the reversal concrete:

| Feature | 2017 test AUC | UNSW test AUC | Direction |
|---|---:|---:|---|
| `bwd_packet_length_mean` | 0.965 | 0.235 | reversed |
| `flow_bytes_per_s` | 0.416 | 0.171 | weak / reversed |
| `total_fwd_packets` | 0.707 | 0.285 | reversed |
| `fwd_init_win_bytes` | 0.736 | 0.898 | same |
| `flow_duration` | 0.719 | 0.730 | same |

Backward packet length is almost perfectly discriminative on 2017, but on UNSW
attacks have *smaller* backward packets than benign traffic, so a tree that
splits on this feature makes the opposite decision. With many such features, the
forest's vote can systematically favour benign traffic in the target domain.

This does not mean the classifier is broken. It means a model trained on one
network environment does not transfer to another without adaptation. The
combined model avoids the worst of this because it sees both distributions, but
its UNSW false-positive rate (2.6%) is still much higher than its 2017 rate
(0.03%).

A standardized logistic-regression baseline was repeated over five source
samples of 150,000 rows because its result is sensitive to which flows are
sampled:

| Model | UNSW→2017 AUC | 2017→UNSW AUC |
|---|---:|---:|
| Random Forest (100 trees) | 0.492 | 0.400 |
| Logistic regression, mean ± std | 0.507 ± 0.123 | 0.593 ± 0.028 |
| Logistic regression, range | 0.349–0.655 | 0.546–0.619 |

The linear model is also near random and highly unstable on the UNSW→2017
direction. Anti-generalisation is therefore not a property of the Random Forest
alone: neither model transfers across environments, and the forest is simply
more consistently below 0.5.

### 4.4 Adversarial validation

A Random Forest was trained on 200,000 flows (100,000 per dataset) to predict
dataset origin from the same 77 features.

| Metric | Value |
|---|---:|
| Origin ROC-AUC | 1.0000 |
| Origin accuracy | 0.9999 |
| Rows | 200,000 |

The two datasets are almost perfectly separable by their feature distributions.
The strongest origin features are `bwd_init_win_bytes`, `subflow_bwd_bytes`,
`subflow_fwd_bytes`, `bwd_packet_per_bulk_avg` and `syn_flag_count`.

An AUC of essentially 1.0 is the expected explanation for the LODO failure:
before the model ever sees a label, the inputs already reveal which environment
a flow came from. Any classifier trained on one environment is therefore
learning environment-specific shortcuts as well as attack behaviour.

This also means that a random train/test split within the combined data would
overstate generalisation. The temporal and LODO protocols are essential, and the
combined model should be recalibrated on local traffic before deployment.

### 4.5 Figures

Each run directory contains ROC, precision-recall, calibration and confusion
matrix plots, plus a top-25 feature-importance chart. The most important
features in the headline model are initial forward window size, backward
packet-length statistics, packet-length variance and backward segment size —
flow-shape signals rather than raw byte counts.

### 4.6 Energy-based Flow Classifier (separate experiment)

The EFC is a single-class, benign-only model: it learns an energy over
discretised flow features and flags flows whose energy is above a threshold set
at 1% FPR on validation benign traffic. It is implemented as an isolated
experiment in `src/flowclassifier/efc_experiment.py` and writes to
`experiments/efc/` and `reports/efc/`; the Random Forest artifacts are untouched.
The model uses 100,000 benign training flows (balanced across source datasets),
20 quantile bins and the protocol column as categorical.

| Protocol | Test rows | ROC-AUC | PR-AUC | F1 | Recall | FPR |
|---|---:|---:|---:|---:|---:|---:|
| Chronological, combined | 400,000 | 0.912 | 0.626 | 0.440 | 0.308 | 0.90% |
| Cross-day, combined | 400,000 | 0.956 | 0.837 | 0.567 | 0.411 | 0.87% |
| LODO UNSW→2017 | 200,000 | 0.384 | 0.220 | 0.254 | 0.326 | 49.09% |
| LODO 2017→UNSW | 200,000 | 0.378 | 0.055 | 0.093 | 0.489 | 68.36% |
| 2018 external (chronological model) | 400,000 | 0.564 | 0.060 | 0.039 | 0.047 | 7.79% |

Three conclusions follow. First, the EFC is clearly worse than the supervised
forest in-domain (0.912 versus 0.997 ROC-AUC), and at a 1% FPR operating point it
misses most attacks because their energies overlap the benign density. Second,
its LODO AUCs are also below 0.5 and it alarms on half to two-thirds of target
benign flows at the source threshold, so a benign-density model inherits the same
environment dependence as the forest. Third, on 2018 it is near chance and only
DDoS-LOIC-HTTP reaches useful recall (0.51); DoS Hulk, DDoS-HOIC, brute force and
infiltration are not.

Per-family recall on the validation set reproduces the known EFC weakness on
reconnaissance-style traffic: DDoS 0.43, SSH-Patator 0.47, Exploits 0.18,
Fuzzers 0.02, Reconnaissance 0.00 and Infiltration-Portscan 0.005. The published
0.86 open-set AUROC was obtained with a random split; the temporal, cross-day and
cross-dataset protocols used here are substantially harder. Full tables and the
per-file 2018 breakdown are in `reports/efc/summary.md`.

## 5. Discussion

### 5.1 Deduplication changes the story

Raw duplicate rates are 18.4% for 2017 and 46.2% for UNSW. Training and testing
on the raw data would place identical flows on both sides of the split. The
reported results are deliberately post-dedup and are therefore lower, but more
honest. Any comparison with published results must account for whether those
results deduplicated.

### 5.2 Domain shift is the main limitation

The model performs almost perfectly on 2017 and much worse on UNSW. This is
consistent with the adversarial-validation result: dataset origin is predicted
with AUC 1.0000 from the flow features alone. Under LODO the effect is extreme —
ROC-AUC 0.492 for UNSW→2017 and 0.400 for 2017→UNSW. The model is worse than
random because several discriminative features reverse direction between
environments: 24 of 77 features flip sign between the two captures. The largest
reversal is the backward packet-length block (`bwd_packet_length_std`
rank-biserial +0.889 on 2017 versus −0.510 on UNSW), while initial-window
features stay stable (`fwd_init_win_bytes` +0.631/+0.800/+0.891 across 2017,
UNSW and 2018). A logistic baseline is also near random (0.507 and 0.593), so
this is not only a tree-model failure. In an IDS deployment the model must be
trained or recalibrated on a sample of local traffic before use; a model trained
in a different network is not safe even as a zero-shot detector. The full
correlation tables and figures are in
[`reports/feature-label/feature-label-correlation.md`](../reports/feature-label/feature-label-correlation.md).
The attack-type breakdown shows the reversal is conditional: DoS has a positive
packet-length signature in 2017 and 2018 but a negative one in UNSW, while
Portscan is stable across 2017 and 2018. See
[`reports/attack-type/attack-type-correlation.md`](../reports/attack-type/attack-type-correlation.md).
A first feature-subset ablation (2017 → UNSW only) found that a source-selected
5-feature logistic model raises target AUC from 0.400 to 0.711 and F1 from 0.085
to 0.648, but only at a 3.05% FPR; at a strict 1% target FPR it has no recall.
Ten to twenty features are worse. See
[`reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md`](../reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md).

The reverse direction (2018 → 2017) uses only source-selected correlated
features and gives a more optimistic ranking but the same operating-point
lesson. A 20-feature set selected on 2018 only and pruned to |Spearman| ≤ 0.95
reaches ROC-AUC 0.946 and PR-AUC 0.684 on the 1.71M deduplicated 2017 target,
but its source-F1 threshold yields F1 0.030 and 1.5% recall. At a 1% target-FPR
budget it reaches only 1.6% recall, so AUC hides a low-FPR cliff. The best
logistic set (15 features) reaches AUC 0.902 and F1 0.605 at a 12.5% FPR
operating point; adding five more ranked features collapses it to AUC 0.644,
while pruning redundant columns improves the forest from 0.863 to 0.946 but not
the linear model (0.627). See
[`reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md`](../reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md).

### 5.3 Calibration and operating point

Isotonic calibration makes probabilities usable for fusion, but it does not fix
domain shift: a probability of 0.8 means “80% attack” only under the validation
distribution. The fusion layer should treat the flow score as one calibrated
signal among several and should be validated on joint data. The 1% FPR
operating point is a sensible starting point for an IDS: it keeps UNSW false
positives near 1.2% while retaining 67% of UNSW attacks and 99% of 2017 attacks.

### 5.4 Real-time behaviour

The forest scores a flow in microseconds in batch. The real cost is computing
the 77 flow statistics, which requires the flow to end or time out. The model is
therefore suited to near-real-time scoring of completed flows, not per-packet
classification. Fusion with a packet-level text model requires buffering until
the flow closes, or a separate early-flow model trained on truncated windows.

## 6. Limitations and threats to validity

- Label noise in both datasets; UNSW's flow file is 97.5% benign before
  sampling, and its attack labels are coarse.
- Single-flow granularity: no host history, multi-flow campaigns or time-window
  context.
- The chronological test set is dominated by late-day DDoS traffic on 2017;
  family-level conclusions for 2017 should be read together with the cross-day
  results.
- The UNSW timestamps cover only a few days in 2015, so “temporal” validation
  there is really cross-day validation.
- Random Forest is not the strongest model for tabular domain shift, but a
  logistic baseline is also near random here; changing the model alone is
  unlikely to fix LODO. Domain adaptation or local retraining is the
  higher-leverage direction.
- Only two datasets are used; results should not be generalised to all networks.

## 7. Reproducibility

```powershell
python -m src.flowclassifier.cli pipeline --force
python -m src.flowclassifier.cli train --split time
python -m src.flowclassifier.cli train --split day
python -m src.flowclassifier.cli lodo --split day --trees 100
python -m src.flowclassifier.cli adversarial
python -m src.flowclassifier.cli baseline --split day
python -m src.flowclassifier.cli report
python -m pytest -q

# Separate EFC experiment (needs requirements-efc.txt)
python -m src.flowclassifier.cli efc --split time
python -m src.flowclassifier.cli efc --split day
python -m src.flowclassifier.cli efc --split day --train-datasets cic-unsw-nb15 --eval-datasets cic-ids-2017
python -m src.flowclassifier.cli efc --split day --train-datasets cic-ids-2017 --eval-datasets cic-unsw-nb15
python scripts/build_efc_summary.py
```

Outputs land in `data/processed/`, `runs/`, `reports/rf-summary/summary.md`, and for the
EFC experiment in `experiments/efc/` and `reports/efc/`. The
`verify` command re-asserts that splits share no feature-identical rows.
