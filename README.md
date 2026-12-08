# Flow Classifier

Binary network-flow classifier (benign vs. attack) for CIC-IDS2017 and
CIC-UNSW-NB15, built with scikit-learn `RandomForestClassifier`. The project
emphasises leakage-safe evaluation: exact duplicate flows are removed before
splitting, and both temporal and cross-dataset (leave-one-dataset-out)
protocols are reported.

This model is designed to be fused with a separate text classifier. It scores
**completed flows** and returns a calibrated attack probability through a small
stable interface (`FlowScorer`).

Every experiment and its saved results are indexed in
[`docs/EXPERIMENTS.md`](docs/EXPERIMENTS.md). A short Turkish class summary is
available as [`docs/SUNUM_TR.pdf`](docs/SUNUM_TR.pdf) (source:
`docs/SUNUM_TR.md`).

## Scope

| Dataset | Source | Raw rows | Unique rows | Benign | Attack | Dates |
|---|---|---:|---:|---:|---:|---|
| CIC-IDS2017 | `data/raw/cic-ids-2017/*.csv` | 2,099,976 | 1,712,807 | 1,423,258 | 289,549 | 3–7 Jul 2017 |
| CIC-UNSW-NB15 | `data/raw/cic-unsw-nb15/CICFlowMeter.csv` | 3,540,241 | 1,903,290 | 1,823,243 | 80,047 | 22 Jan, 17–18 Feb 2015 |
| **Combined** | | **5,640,217** | **3,616,097** | **3,246,501** | **369,596** | |

- 76 CICFlowMeter flow statistics plus `Protocol` (77 features).
- Labels are binary: `BENIGN`/`Benign` → 0, everything else → 1. CIC-IDS2017
  `- Attempted` variants count as attacks.
- Exact duplicates on the 77-feature vector are removed per dataset; duplicate
  groups with conflicting binary labels are dropped. Cross-dataset hashes were
  verified to be disjoint as well.
- CIC-DDoS2019 and CSE-CIC-IDS2018 are present under `data/raw` but are
  intentionally left out of the active config because of their size and narrow
  focus. The ETL is source-agnostic; adding a dataset means adding an entry to
  `configs/default.yaml` and a timestamp format if needed.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Dataset download links are listed in `data/raw/datasets.txt`. The pipeline
expects the raw layout above.

## Reproduce

Run everything from the repository root.

```powershell
# 1. CSV -> parquet, audit, dedup, split, split-leakage checks
python -m src.flowclassifier.cli pipeline --force

# 2. Headline combined model with the chronological split
python -m src.flowclassifier.cli train --split time

# 3. Cross-day stress test (2017 Friday; UNSW 18 Feb)
python -m src.flowclassifier.cli train --split day

# 4. Leave-one-dataset-out (2017 -> UNSW, UNSW -> 2017)
python -m src.flowclassifier.cli lodo --split day --trees 100

# 5. Re-check split integrity at any time
python -m src.flowclassifier.cli verify --split both

# 6. Domain-shift analysis and a Markdown run summary
python -m src.flowclassifier.cli adversarial
python -m src.flowclassifier.cli baseline --split day
python -m src.flowclassifier.cli report

# 7. External CSE-CIC-IDS2018 check (4M rows: 400k per file)
python -m src.flowclassifier.cli sample-external --per-file 400000
python -m src.flowclassifier.cli eval-external `
  --data data/processed/cic-ids-2018-4m.parquet `
  --models runs/<run>/model.joblib

# 8. Feature-malicious label correlation figures and report
python scripts/plot_feature_label_correlation.py

# 9. Attack-type (family vs benign) correlation figures and report
python scripts/plot_attack_type_correlation.py

# 10. Turkish class summary PDF
python scripts/build_turkish_pdf.py

# 11. Reverse-direction feature ablation (2018 -> 2017)
python scripts/run_cross_dataset_ablation.py

# 12. Decision-policy benchmark across the four transfer folds
python scripts/diagnose_decision_policy.py
```

Useful options:

```powershell
# Smaller training runs for iteration
python -m src.flowclassifier.cli train --split time --trees 10 --max-train-rows 150000

# Score a CSV of flows (raw CICFlowMeter column names are accepted)
python -m src.flowclassifier.cli predict `
  --model runs/<run>/model.joblib `
  --input flows.csv `
  --output scored.csv

# Score one JSON record
python -m src.flowclassifier.cli predict `
  --model runs/<run>/model.joblib `
  --input flow.json --json

# Re-evaluate every stored threshold on a test split (writes eval_thresholds.json)
python -m src.flowclassifier.cli thresholds `
  --model runs/<run>/model.joblib --split day
```

Each training run writes a self-contained directory under `runs/`:

```
runs/<timestamp>_rf_<split>/
  model.joblib          # forest + calibrator + threshold + metadata
  config.yaml
  metrics.json
  thresholds.json
  per_group.json        # per-dataset and per-original-label results
  feature_importance.csv/.png
  roc_curve.png
  pr_curve.png
  calibration.png
  confusion_matrix.png
  run.json
```

A full write-up draft with methodology, result tables and discussion is in
[`docs/REPORT.md`](docs/REPORT.md). Generated run outputs land in `runs/` and a
Markdown summary can be produced with `python -m src.flowclassifier.cli report`.

## Evaluation protocols

**Chronological (`--split time`).** Within each source file, rows are sorted by
timestamp and split 70/15/15 into train/validation/test. This tests temporal
drift. Because attack families are not uniformly distributed over time, the
final 15% of a file can be dominated by whichever family occurs last; use the
cross-day protocol for family-level conclusions.

**Cross-day (`--split day`).**

- CIC-IDS2017: train 3–5 Jul (Mon–Wed), validate 6 Jul (Thu), test 7 Jul (Fri).
  Friday introduces Portscan, DDoS and Botnet traffic that the model never sees.
- CIC-UNSW-NB15: train 22 Jan, validate 17 Feb, test 18 Feb.

**Leave-one-dataset-out (`lodo --split day`).**

- Train on CIC-IDS2017's train+test days, validate on its held-out day, score
  all of UNSW's test day. Then the reverse.
- The threshold is selected on the source validation set and applied unchanged
  to the target dataset. Target labels are never used for tuning.
- Report ROC-AUC and PR-AUC alongside the operating point because the threshold
  is not adapted to the target domain.

## Headline results (chronological split)

Test set: 542,418 flows, 49,123 attacks (9.1%). Threshold selected by best F1
on the validation set after isotonic calibration.

| Metric | Value |
|---|---:|
| Threshold | 0.464 |
| Precision | 0.869 |
| Recall / TPR | 0.933 |
| F1 | 0.900 |
| False-positive rate | 1.40% |
| ROC-AUC | 0.9970 |
| PR-AUC | 0.9673 |
| Brier score | 0.0130 |

At the 1% FPR operating point: recall 0.871, precision 0.928.
At the 0.1% FPR operating point: recall 0.786, precision 0.975.
Fixed 0.5 performs marginally better on test (F1 0.902) than the
validation-selected F1 threshold (0.900).

Per dataset at the F1 threshold:

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 | 256,924 | 30,378 | 0.998 | 0.993 | 0.995 | 0.03% |
| CIC-UNSW-NB15 | 285,494 | 18,745 | 0.697 | 0.835 | 0.760 | 2.56% |

The combined score is strong but partly hides domain shift: UNSW benign flows
are much more likely to be flagged than 2017 benign flows. Per-family recall in
`per_group.json` shows the expected weak spots, e.g. `Analysis` (10%),
`Botnet - Attempted` (4%) and `Fuzzers` (73%) on the UNSW test day.

## Cross-day stress test

Training on 3–5 Jul, validating on 6 Jul and testing on 7 Jul (Friday) tests
unseen attack families. The calendar split also holds out UNSW 18 Feb.

Test set: 1,031,710 flows, 147,145 attacks. Validation-selected threshold: 0.336.

| Dataset | Rows | Attacks | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|
| CIC-IDS2017 (Friday) | 346,315 | 98,635 | 0.976 | 0.991 | 0.984 | 0.96% |
| CIC-UNSW-NB15 (18 Feb) | 685,395 | 48,510 | 0.469 | 1.000 | 0.638 | 8.63% |
| **Combined** | **1,031,710** | **147,145** | **0.718** | **0.994** | **0.834** | **6.49%** |

Overall ROC-AUC is 0.965 and PR-AUC is 0.754. The aggregate F1 masks a threshold
cliff: Friday DDoS/Portscan/Botnet flows all receive the same isotonic
probability, 0.361, only 0.025 above the validation threshold. At threshold
0.5, Friday recall drops to zero while UNSW F1 becomes 0.675 at 1.16% FPR. The
final cross-day results are in the report and `runs/*_rf_day/per_group.json`.

## Cross-dataset generalisation

LODO (100 trees per fold, threshold selected on the source validation day):

| Train on | Test on | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---|---|---:|---:|---:|---:|---:|
| UNSW | CIC-IDS2017 Friday | 0.000 | 0.000 | 0.000 | 2.02% | 0.492 | 0.321 |
| CIC-IDS2017 | UNSW 18 Feb | 0.047 | 0.413 | 0.085 | 63.34% | 0.400 | 0.061 |

Both ROC-AUCs are below 0.5: the model anti-generalises. The feature–label
correlation analysis shows 24 of 77 features reverse sign between the two
captures, led by the backward packet-length block (`bwd_packet_length_std`:
rank-biserial +0.889 on 2017 vs −0.510 on UNSW). See
[`reports/feature-label/feature-label-correlation.md`](reports/feature-label/feature-label-correlation.md)
and `reports/feature-label/figures/`. Adversarial validation predicts dataset
origin from the 77 features with ROC-AUC 1.0000 and accuracy 0.9999, confirming
that the two environments are almost perfectly separable before any label is
used. The attack-type breakdown shows that the shift is conditional rather than
uniform: the DoS packet-length signature is positive in 2017 and 2018 but
negative in UNSW, while Portscan is stable across 2017 and 2018. See
[`reports/attack-type/attack-type-correlation.md`](reports/attack-type/attack-type-correlation.md) and
`reports/attack-type/figures/`.

A first feature-subset ablation (2017 → UNSW only) found that a 5-feature
source-selected logistic model improves target ROC-AUC from 0.400 to 0.711 and
F1 from 0.085 to 0.648, but only at a 3.05% FPR operating point; at a strict 1%
target FPR it has no recall. The 10–20 feature sets are worse than the 5-feature
set. See
[`reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md`](reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md).

The reverse direction (2018 → 2017) uses only source-selected correlated
features and shows the same operating-point failure. Training on the 4M
CSE-CIC-IDS2018 sample and scoring the 1.71M CIC-IDS2017 flows after removing
exact cross-dataset duplicates, a 20-feature collinearity-pruned set selected on
2018 alone reaches ROC-AUC 0.946 and PR-AUC 0.684, but its source-F1 threshold
gives F1 0.030 and only 1.5% recall. A 1% target-FPR threshold recovers just
1.6% recall, so aggregate AUC hides a low-FPR cliff. The best logistic set (15
features) reaches ROC-AUC 0.902 and F1 0.605, but at a 12.5% FPR operating
point. Adding the next five ranked features collapses logistic AUC to 0.644;
pruning redundant columns improves the forest (0.946 versus 0.863) but does not
rescue the linear model (0.627). See
[`reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md`](reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md).

This is the main scientific finding of the project: a strong in-distribution
flow classifier is not a safe zero-shot cross-network detector. A standardized
logistic-regression baseline is also near random (AUC 0.507 ± 0.123 and
0.593 ± 0.028 over five samples), so the failure comes from the data, not just
from the choice of tree model. Train and calibrate on the deployment
environment, or use domain adaptation.

### Ranking versus decision policy

Every figure above measures a single threshold transported from the source. That
conflates two different failures, and [`reports/decision-policy/summary.md`](reports/decision-policy/summary.md)
separates them by scoring the same model once per fold and varying only the rule
that turns a score into an alarm. At a 1% target benign budget:

| Fold | ROC-AUC | transported | single threshold | per-segment | budget allocated by attack mass |
|---|---:|---:|---:|---:|---:|
| 2018 → 2017 | 0.929 | 99.64% (36.07% FPR) | 1.15% | 0.98% | 25.01% |
| 2017 → 2018 | 0.562 | 13.76% (6.06% FPR) | 0.98% | 10.39% | 15.30% |
| 2017 → UNSW | 0.563 | 73.62% (63.71% FPR) | 0.25% | 10.90% | 10.75% |
| UNSW → 2017 | 0.378 | 0.00% | 0.00% | 0.18% | 3.62% |

Three things follow. First, on the fold that ranks best (2018 → 2017) the
*policy* is the bottleneck: a single threshold recovers 1.15% of attacks while
reallocating the same budget across destination-port segments by attack mass
recovers 25%. Second, giving every segment an equal share is not a free win — it
helps the weak-ranking folds and hurts the strong-ranking one, because 94% of
2017 attacks sit on one port segment that needs more than an equal share. Third,
a transported threshold has no FPR control at all: the same rule alarms on 63.7%
of benign flows in one direction and recovers nothing in the other. Only the
fourth fold is genuinely ranking-limited, where no policy reaches 4%.

A conditional rule is not a point on the global ROC curve, so "recall at 1%
target FPR" quoted from one threshold describes the threshold, not the model.

## External check: CSE-CIC-IDS2018

A 4,000,000-row sample (400,000 reservoir-sampled rows per file, 5.54% attack)
gives a third cross-environment point. At each model's own validation
threshold:

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chronological `rf_time` | 0.464 | 0.899 | 0.109 | 0.194 | 0.07% | 0.7467 | 0.2760 |
| Cross-day `rf_day` | 0.336 | 0.256 | 0.354 | 0.297 | 6.02% | 0.6538 | 0.1401 |
| LODO UNSW → 2017 | 0.385 | 0.000 | 0.000 | 0.000 | 0.00% | 0.3284 | 0.0431 |
| LODO 2017 → UNSW | 0.500 | 0.417 | 0.359 | 0.386 | 2.94% | 0.7013 | 0.2678 |

The chronological model still ranks some families well (brute force AUC 0.99,
infiltration 0.98, portscan 0.98) but misses the 2018 flood families: DoS Hulk
(97,703 flows) and DDoS-HOIC (62,284) receive mean probabilities 0.003 and
0.040, i.e. below benign traffic. At a 1% FPR threshold fitted on 2018 itself
the headline model reaches F1 0.301 (precision 0.618, recall 0.199). This is
the same domain-shift story as LODO, with a different attack mix.

## Energy-based Flow Classifier (separate experiment)

A benign-only open-set comparison lives entirely in separate directories:
`src/flowclassifier/efc_experiment.py`, `experiments/efc/` for artifacts
(git-ignored) and `reports/efc/` for the consolidated summary; the per-run
reports are under `reports/efc/runs/`. The Random
Forest pipeline, artifacts and reports are not touched.

The EFC learns a Potts-model energy over 20 quantile bins of the same 77 features
and flags flows above a threshold set at 1% FPR on validation benign traffic.
Fitting uses 100,000 benign flows (balanced across source datasets; the 2017-only
and date-window runs use benign flows from the relevant days); attacks are never
used for fitting or threshold selection.

| Protocol | Test rows | ROC-AUC | PR-AUC | F1 | Recall | FPR |
|---|---:|---:|---:|---:|---:|---:|
| Chronological, combined | 400,000 | 0.912 | 0.626 | 0.440 | 0.308 | 0.90% |
| Cross-day, combined | 400,000 | 0.956 | 0.837 | 0.567 | 0.411 | 0.87% |
| LODO UNSW→2017 | 200,000 | 0.384 | 0.220 | 0.254 | 0.326 | 49.09% |
| LODO 2017→UNSW | 200,000 | 0.378 | 0.055 | 0.093 | 0.489 | 68.36% |
| Chronological, CIC-IDS2017 only | 200,000 | 0.946 | 0.625 | 0.253 | 0.155 | 0.95% |
| Mon/Tue benign → Wed–Fri + Tue attacks | 1,072,532 | 0.898 | 0.711 | 0.262 | 0.155 | 1.03% |
| 2018 external (chronological model) | 400,000 | 0.564 | 0.060 | 0.039 | 0.047 | 7.79% |

The EFC is a useful negative result. It ranks flows worse than the supervised
forest in-domain (0.912 versus 0.997) and only catches 31% of attacks at 1% FPR.
Its LODO folds also anti-generalise (AUC below 0.5, 49–68% target FPR) and it is
near chance on 2018, detecting only DDoS-LOIC-HTTP with meaningful recall (0.51).
Fitting only on early-week 2017 benign and testing the remaining days gives
ROC-AUC 0.898 but the same 15.5% recall at 1% FPR: FTP-Patator (0.994), DoS
Slowloris and DDoS rank well, while the 158k-flow DoS Hulk family (0.004) and
Portscan (0.004) dominate and are missed, and Thursday is effectively chance.
A benign-density model therefore inherits the same environment dependence as the
forest; the published 0.86 AUROC used a random split, not the
chronological/cross-dataset protocol used here. Full tables are in
[`reports/efc/summary.md`](reports/efc/summary.md).

```powershell
python -m pip install "cython>=3.0" setuptools wheel
python -m pip install --no-build-isolation "git+https://github.com/EnergyBasedFlowClassifier/EFC-package.git"

python -m src.flowclassifier.cli efc --split time --rf-model runs/20261205-230903_rf_time/model.joblib
python -m src.flowclassifier.cli efc --split day --rf-model runs/20261205-233503_rf_day/model.joblib
python -m src.flowclassifier.cli efc --split day --train-datasets cic-unsw-nb15 --eval-datasets cic-ids-2017
python -m src.flowclassifier.cli efc --split day --train-datasets cic-ids-2017 --eval-datasets cic-unsw-nb15
python -m src.flowclassifier.cli efc --train-dates 2017-07-03 2017-07-04 --test-dates 2017-07-05 2017-07-06 2017-07-07 --include-train-attacks --val-frac 0.15 --max-eval-rows 0 --train-datasets cic-ids-2017 --eval-datasets cic-ids-2017
python scripts/build_efc_summary.py
```

## Model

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

Preprocessing:

1. Cast the 77 columns to numeric.
2. Replace `±inf` with `NaN`.
3. Fill missing values with the sentinel `-999.0` (not `-1`, which is a valid
   value for some CICFlowMeter features).
4. Cast to `float32`.

The sentinel makes inference independent of scikit-learn's NaN-handling
version. The artifact is about 11 MB compressed for 150 trees, so load time is
not a problem.

## Real-time interface

`FlowScorer` accepts either raw CICFlowMeter column names or canonical names.
`score_one` returns:

```json
{
  "attack_probability": 0.87,
  "attack_label": 1,
  "threshold": 0.464,
  "model_version": "20261205-230903_rf_time"
}
```

`score_frame` adds `attack_probability` and `attack_label` columns.
`score_event(record, flow_id=..., timestamp=...)` returns the JSON contract
below. The corresponding event contract for fusion with the text model is:

```json
{
  "flow_id": "5-tuple-or-event-id",
  "timestamp": "...",
  "flow_attack_probability": 0.87,
  "flow_label": 1,
  "flow_threshold": 0.464,
  "flow_model_version": "rf-flow-v1"
}
```

The text classifier should expose `text_attack_probability` in the same event.
A reasonable first fusion is noisy-OR:

```python
p_fused = 1 - (1 - p_flow) * (1 - p_text)
```

Calibrate both models first. Collect joint labelled predictions if you want to
fit a logistic stacker later.

**Latency caveat.** Features such as `Flow Duration`, IAT statistics and
active/idle times are only final once a flow ends or times out. This model is
therefore intended for near-real-time scoring of **completed flows** (e.g.
after a 120 s flow timeout), not per-packet scoring. If per-packet alerts are
required, buffer packets until the flow closes or train a separate early-flow
model on truncated windows; the public datasets do not provide those windows.

## Repository layout

```
configs/default.yaml              datasets, splits, RF hyperparameters
docs/REPORT.md                    narrative report
docs/EXPERIMENTS.md               full experiment log with all result tables
docs/SUNUM_TR.pdf                 short Turkish class summary
data/                             raw Kaggle captures and processed parquet (git-ignored)
runs/                             per-run training artifacts (git-ignored)
experiments/                      raw JSON/model outputs of EFC and ablations (git-ignored)
reports/                          one directory per experiment (see reports/README.md)
src/flowclassifier/schema.py      canonical 77-feature schema, label mapping
src/flowclassifier/config.py      config loading and path handling
src/flowclassifier/ingest.py      audit, CSV->parquet, dedup, splits, verification
src/flowclassifier/train.py       RF training, calibration, metrics, curves
src/flowclassifier/predict.py     FlowScorer and chunked CSV scoring
src/flowclassifier/adversarial.py dataset-origin classifier (domain shift)
src/flowclassifier/baselines.py   logistic-regression LODO baseline
src/flowclassifier/efc_experiment.py  isolated benign-only EFC experiment
src/flowclassifier/feature_label.py   feature-to-label correlation diagnostics
src/flowclassifier/cross_dataset.py   cross-dataset dedup, split and feature-selection helpers
src/flowclassifier/decision_policy.py decision rules, segmenters and budget allocation
src/flowclassifier/report.py      run summary generation
src/flowclassifier/cli.py         command line entry point
scripts/build_efc_summary.py      aggregate EFC runs into reports/efc/summary.md
scripts/build_report_pdf.py       render docs/REPORT.md to docs/REPORT.pdf
scripts/build_turkish_pdf.py      render docs/SUNUM_TR.md to docs/SUNUM_TR.pdf
scripts/plot_feature_label_correlation.py  per-dataset correlation figures
scripts/plot_attack_type_correlation.py    per-attack-family correlation figures
scripts/run_lodo_feature_ablation.py       2017 -> UNSW feature-subset ablation
scripts/run_cross_dataset_ablation.py      2018 -> 2017 feature-subset ablation
scripts/diagnose_decision_policy.py        decision-policy benchmark across the four transfer folds
requirements.txt                  pinned runtime and test dependencies
requirements-efc.txt              optional EFC dependency (needs C++ build tools)
tests/                            schema, pipeline, split-leakage, scorer tests
```

Run the tests with:

```powershell
python -m pytest -q
```

The split-leakage test is skipped automatically until `pipeline` has produced
`data/processed/dataset.parquet`.

## Threats to validity

- **Deduplication matters.** Exact duplicates are 18.4% of CIC-IDS2017 and
  46.2% of UNSW. Keeping them would place near-identical rows in train and test
  and inflate every metric. The reported numbers are post-dedup.
- **Class imbalance.** After dedup the data is ~90% benign, so accuracy is
  misleading. Precision, recall, F1, PR-AUC and FPR are the relevant metrics.
- **Domain shift.** UNSW benign traffic already has a 2.6% FPR in the combined
  model. LODO is the honest measure of cross-environment generalisation; both
  folds score below random AUC because several discriminative features reverse
  direction between environments. Random Forests cannot extrapolate beyond the
  feature ranges seen in training, and a logistic baseline fails similarly.
- **Label quality.** CIC-IDS2017 and UNSW have known labelling noise, and
  UNSW's `CICFlowMeter.csv` is 97.5% benign in its raw form. Original labels are
  retained only for per-family analysis, never as features.
- **Single flow granularity.** The model sees one completed flow at a time and
  has no notion of multi-flow campaigns, host history or time-window context.
