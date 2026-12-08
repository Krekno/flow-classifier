# Cross-year generalisation: train on CSE-CIC-IDS2018, test on CIC-IDS2017

Plan for a single-direction transfer experiment (RF-11 / RF-12 in
`docs/EXPERIMENTS.md`). This document is the design; the results tables stay
empty until the runs exist.

## 1. The question

Can a binary flow classifier trained only on **CSE-CIC-IDS2018** detect attacks
in **CIC-IDS2017** one year later, without seeing a single 2017 row?

This is worth running because it is the **most favourable** cross-environment
test this repository can construct, and therefore the strongest available
evidence either way:

| Pairing | Testbed | Capture tool | Years apart | Overlapping attack families | Already measured |
|---|---|---|---|---|---|
| 2017 → UNSW | different universities | CICFlowMeter | 2 | few | yes, AUC 0.400 |
| UNSW → 2017 | different universities | CICFlowMeter | 2 | few | yes, AUC 0.492 |
| 2017 → 2018 | same CIC lab | CICFlowMeter | 1 | many | yes, AUC 0.747 (external check) |
| **2018 → 2017** | **same CIC lab** | **CICFlowMeter** | **1** | **many** | **not measured** |

The existing LODO folds fail hard (AUC 0.400 and 0.492, i.e. below random).
Those two datasets come from different institutions, so a reviewer can argue
the failure is "different networks, of course it fails". 2017 and 2018 were
captured on the same testbed, with the same sensor, the same attack tooling and
substantially the same attack families (DoS Hulk, GoldenEye, Slowloris,
slowhttptest, DDoS, FTP/SSH brute force, web attacks, infiltration, botnet).
If the model still fails here, the domain-shift conclusion is much harder to
dismiss, because the usual excuses are removed.

It is also the missing half of an existing measurement. `reports/external-2018`
scores 2017-trained artifacts on 2018, but those artifacts were trained on
2017 **and** UNSW and validated on a 2017 day. The reverse direction with a
clean single-source 2018 model has never been run.

### What is already known (and is not this experiment)

| Existing result | Model | Why it is not 2018 → 2017 |
|---|---|---|
| `rf_time` on 4M 2018 sample: AUC 0.7467, F1 0.194, recall 0.109 | trained 2017 + UNSW | wrong direction, two sources, 2017-derived threshold |
| `rf_day` on 4M 2018 sample: AUC 0.6538, F1 0.297 | trained 2017 + UNSW | wrong direction |
| LODO 2017 → UNSW: AUC 0.400 | 2017 single source | different testbed; 2018 never a source |
| LODO UNSW → 2017: AUC 0.492 | UNSW single source | different testbed; 2018 never a source |

## 2. Hypothesis and pre-registered decision rule

**H1 (feature signatures are environment-invariant).** The 77 CICFlowMeter
features carry attack signal that survives a year of capture change, so the
frozen model ranks 2017 attacks above 2017 benign flows: ROC-AUC ≥ 0.90 on the
2017 target.

**H0 (fragility).** Ranking collapses out of distribution: ROC-AUC ≤ 0.65.

Primary metric: **ROC-AUC on the 2017 target** (threshold-free, unaffected by
calibration drift). Secondary: PR-AUC, F1 at the frozen validation threshold,
and false-positive rate on 2017 benign traffic.

| Outcome | Reading | Follow-up |
|---|---|---|
| AUC ≥ 0.90 and FPR ≤ 1% at frozen threshold | transfer succeeds; cross-year drift is not the problem in this testbed | revisit the LODO conclusion; check whether per-family recall holds |
| 0.70 ≤ AUC < 0.90 | partial: signal survives but the operating point does not | recalibrate on target; report threshold cost explicitly |
| 0.50 ≤ AUC < 0.70 | weak ranking; only some families survive | per-family AUC table becomes the headline |
| AUC < 0.50 | anti-generalisation, same as LODO | strongest version of the project's negative result |

Pre-register this table before looking at the numbers, and do not re-tune the
fold or the threshold after seeing the target AUC.

## 3. Data inventory (measured on the current workspace)

### 3.1 2018 source

| Item | Value |
|---|---|
| Raw files | 10 CSVs, `data/raw/cse-cic-ids-2018/`, ~37 GB |
| Rows per file (measured) | 6,054,702 in `DDoS1-Tuesday-20-02-2018.csv` |
| Estimated raw total | ~50–60 M rows |
| Existing sample | `data/processed/cic-ids-2018-4m.parquet`, 4,000,000 rows, 473 MB |
| After exact dedup | 3,169,336 rows (−20.8%) |
| Attacks after dedup | 198,617 (6.27%) |
| Files after dedup | 10 |

Per-file composition after dedup (sample):

| File | Rows | Attacks | Attack % |
|---|---:|---:|---:|
| Botnet-Friday-02-03-2018 | 316,231 | 9,144 | 2.89 |
| Bruteforce-Wednesday-14-02-2018 | 338,296 | 6,361 | 1.88 |
| DDoS1-Tuesday-20-02-2018 | 314,469 | 19,084 | 6.07 |
| DDoS2-Wednesday-21-02-2018 | 322,455 | 62,396 | 19.35 |
| DoS1-Thursday-15-02-2018 | 318,532 | 2,721 | 0.85 |
| DoS2-Friday-16-02-2018 | 331,013 | 97,706 | 29.52 |
| Infil1-Wednesday-28-02-2018 | 308,456 | 776 | 0.25 |
| Infil2-Thursday-01-03-2018 | 309,993 | 398 | 0.13 |
| Web1-Thursday-22-02-2018 | 306,705 | 12 | 0.00 |
| Web2-Friday-23-02-2018 | 303,186 | 19 | 0.01 |

Per-day families: 14 Feb FTP/SSH brute force; 15 Feb DoS GoldenEye/Slowloris;
16 Feb DoS Hulk; 20 Feb DDoS LOIC HTTP/UDP; 21 Feb DDoS HOIC; 22–23 Feb web
attacks; 28 Feb and 1 Mar infiltration; 2 Mar Botnet Ares.

### 3.2 2017 target

Post-dedup `dataset.parquet`, `dataset == 'cic-ids-2017'`: 1,712,807 rows.

| Day | Rows | Attacks | Attack % |
|---|---:|---:|---:|
| 2017-07-03 Mon | 350,405 | 0 | 0.00 |
| 2017-07-04 Tue | 296,842 | 6,972 | 2.35 |
| 2017-07-05 Wed | 459,363 | 177,067 | 38.55 |
| 2017-07-06 Thu | 259,882 | 6,875 | 2.65 |
| 2017-07-07 Fri | 346,315 | 98,635 | 28.48 |

Families present: DoS Hulk 158,449; DDoS 95,144; DoS GoldenEye 7,567;
Infiltration-Portscan 4,738; FTP-Patator 3,972; DoS Slowloris 3,592;
DoS Slowhttptest 3,361 (+1,730 plain); SSH-Patator 2,961; Portscan 1,572;
Web Attack Brute Force 1,292; Botnet 1,183 (+736 plain); Web Attack XSS 655;
Heartbleed 11; and `- Attempted` variants throughout.

Note that Monday is 100% benign: it can only contribute an FPR measurement,
never recall.

### 3.3 Leakage: 2017 and 2018 are *not* disjoint

`docs/EXPERIMENTS.md` records "Cross-dataset feature-hash matches: 0", but that
check covered 2017 vs UNSW only. Measured now, the 2018 sample and 2017 share
**2,217 distinct feature hashes** (0.13% of 2017's 1,712,807):

| Side | Benign hashes | Attack hashes |
|---|---:|---:|
| 2018 sample rows sharing a hash with 2017 | 2,178 | 41 |

These must be removed from the 2017 evaluation set (or from 2018 training),
otherwise a small slice of the target is literally in the training data.
Report the metric with and without the anti-join so the effect is visible.

Near-duplicates (same flow re-captured, not bit-identical) cannot be detected
by hashing. State this as a limitation rather than pretending it is handled.

## 4. Experimental design

### 4.1 Isolation

Do **not** enable `cic-ids-2018` in `configs/default.yaml` and do not rebuild
`data/processed/dataset.parquet`. Enabling it would change `dataset.parquet`
from 3.6 M rows to ~2–4 M + 2018, silently altering the LODO folds and making
RF-3/RF-4 unreproducible, and `build` would need to rewrite a multi-GB file.

Instead, follow the EFC precedent: a separate module, a separate config and a
separate output directory.

| What | Where |
|---|---|
| Config | `configs/transfer.yaml` (new) |
| 2018 source parquet | `data/processed/transfer/cic-ids-2018.parquet` (new) |
| Audit | `data/processed/transfer/audit.json` (new) |
| Runs | `runs/<stamp>_transfer_cic-ids-2018_to_cic-ids-2017_<fold>/` |
| Report | `reports/transfer-2018-2017/summary.md` |
| Untouched | `dataset.parquet`, `runs/*_rf_time`, `runs/*_rf_day`, `runs/*_lodo_*` |

### 4.2 Source sampling: sample first, full ingest as the robustness arm

| Arm | Source | Train rows | RF fit (150 trees) | Use |
|---|---|---|---|---|
| S (primary) | existing 4M sample, deduped | ~1.30 M | ~15–20 min | main result, fast iteration |
| F (robustness) | full raw 2018, deduped | ~15–25 M (cap `--max-train-rows 3000000`) | ~30 min at 3 M rows | checks that file-balancing did not create the result |

The 4M sample is 400,000 reservoir rows per file, so file composition is
*balanced* rather than the natural prevalence (DDoS1 contributes 314 k rows
instead of ~6 M). That is defensible for a detector trained with
`class_weight=balanced_subsample`, but it must be stated, and arm F is what
shows whether it mattered. Full ingest costs ~1 min of CSV scanning plus a few
minutes of dedup and ~2 GB of parquet, so it is affordable; the model fit is
the expensive part, hence the row cap.

### 4.3 Fold definition

**T1 — day holdout (primary).** Mirrors the cross-day protocol: the source
validation window is a whole scenario day with enough attack mass for a stable
F1 threshold, and the source test window follows it chronologically.

| Split | 2018 dates | Rows (sample) | Attacks | Attack % |
|---|---|---:|---:|---:|
| train | 14, 15, 16, 20 Feb | 1,302,272 | 125,872 | 9.67 |
| val | 21 Feb (DDoS HOIC) | 322,521 | 62,396 | 19.35 |
| source test | 22 Feb – 3 Mar (web, infiltration, botnet) | 1,544,543 | 10,349 | 0.67 |

**T2 — per-file chronological (secondary, expected degenerate).** Reproduces
`split_time` exactly: 70/15/15 within each source file by timestamp.

| Split | Rows | Attacks | Attack % |
|---|---:|---:|---:|
| train | 2,218,532 | 169,376 | 7.63 |
| val | 475,400 | 29,241 | 6.15 |
| test | 475,404 | **0** | **0.00** |

T2's test set is attack-free because every 2018 capture ends with a long benign
tail. Measured attack share by timestamp quintile per file:

| File | q1 | q2 | q3 | q4 | q5 |
|---|---:|---:|---:|---:|---:|
| DDoS1 | 1.0 | 29.2 | 0.1 | 0.0 | 0.0 |
| DDoS2 | 0.1 | 0.1 | 32.8 | 63.8 | 0.0 |
| DoS1 | 3.1 | 1.2 | 0.0 | 0.0 | 0.0 |
| DoS2 | 0.0 | 0.0 | 93.1 | 54.5 | 0.0 |
| Bruteforce | 0.0 | 0.1 | 0.0 | 8.8 | 0.6 |
| Botnet | 0.2 | 5.9 | 3.0 | 4.2 | 1.2 |
| Infil1 / Infil2 / Web1 / Web2 | ≤0.7 | ≤0.7 | ≤0.2 | ≤0.4 | 0.0 |

So T2 is run and reported as a **negative methodological finding** ("the
headline `split_time` protocol is degenerate on 2018"), not as an in-domain
ceiling. It also gives a second, attack-richer validation set (6.15%) for
threshold sensitivity.

**In-domain ceiling.** T1's source test is the honest ceiling for T1. Because
its attack share (0.67%) is low, also report a stratified 15% random holdout of
2018 (documented as an optimistic upper bound, never used for threshold
selection) so the "in-domain AUC ≈ 0.99 vs cross-year AUC = ?" contrast is not
confounded by prevalence.

### 4.4 Threshold and calibration protocol

1. Fit the forest on source **train** only.
2. Fit isotonic calibration on source **val** (up to 200 k rows, as today).
3. Select thresholds on source **val**: best-F1 (primary, matching
   `threshold.primary: f1`), 1% FPR, 0.1% FPR, and fixed 0.5.
4. Apply the selected threshold **unchanged** to 2017. 2017 labels are never
   used to pick or adjust a threshold.

Report, for the target only:

| Operating point | Purpose |
|---|---|
| frozen val best-F1 | deployment-honest headline |
| fixed 0.5 | removes calibration from the comparison |
| frozen val 1% FPR | the repo's standard strict operating point |
| target best-F1 (**oracle**) | separates "cannot rank" from "cannot calibrate" |
| target 1% FPR (**oracle**) | same, at the standard operating point |

The oracle rows are diagnostic only and must be labelled as such. Without them
a low F1 is ambiguous: the model may rank well but be miscalibrated, or it may
rank at chance. That distinction is the whole value of this experiment.

Also report threshold sensitivity to the validation day: 21 Feb (19.35%),
16 Feb (29.52%), 28 Feb (0.25%), 0.5. If the frozen threshold moves F1 by more
than ~0.15 across these, the operating point is not transportable and the
report should say so rather than quoting one number.

### 4.5 Leakage controls (all must hold before any number is quoted)

1. Exact dedup within 2018 (already measured: −20.8%), conflicting-label
   duplicate groups dropped, same rule as `ingest.dedup`.
2. Anti-join the 2,217 shared hashes out of the 2017 evaluation frame; report
   how many rows and their labels were excluded.
3. Assert `train ∩ val ∩ source_test = ∅` on `row_hash`.
4. Assert no 2017 row in the target frame shares a hash with 2018 train/val.
5. Assert the target frame never appears in the fit or calibration path
   (no 2017 rows used for threshold selection, calibration or feature choice).
6. Keep `verify_splits`-style checks as a test, not a one-off script.

## 5. Tables the report must contain

1. **Headline** — target ROC-AUC, PR-AUC, F1/precision/recall/FPR at each
   operating point, Brier score.
2. **In-domain vs transfer** — same model on 2018 source test (ceiling) beside
   2017 target, with row and attack counts so prevalence differences are
   visible.
3. **Per day on 2017** — rows, attacks, AUC, F1, FPR, mean probability.
   Monday is FPR-only.
4. **Per family on 2017** — rows, recall, mean probability, and per-family
   **ROC-AUC** (family vs 2017 benign). Per-family AUC is the informative
   number; per-family recall at a frozen threshold mostly restates the
   threshold.
5. **Shared vs non-shared families** — 2017 families also present in 2018
   training (DoS Hulk, GoldenEye, Slowloris, slowhttptest, DDoS, FTP/SSH
   brute force, web attacks, infiltration, botnet) against the rest
   (Heartbleed, and label variants with no 2018 counterpart). Expect the
   shared subset to rank better; quantify it.
6. **Direction symmetry** — 2018 → 2017 next to a pure 2017 → 2018 fold run
   with the same code path, same sample size and same threshold rule, plus
   both in-domain ceilings.
7. **Threshold sensitivity** — table from §4.4.
8. **Leakage audit** — dedup counts, the 2,217 hashes, the excluded rows, and
   the with/without-anti-join metric delta.

## 6. Diagnostics and controls

| ID | Diagnostic | Expected | Purpose |
|---|---|---|---|
| D1 | Adversarial validation 2018 vs 2017 | AUC ≈ 1.00 | confirms the environments are separable before any label is used |
| D2 | Feature–label sign flips 2018 vs 2017 | several flips | explains *which* features reverse, like the 2017↔UNSW analysis |
| D3 | Logistic regression 2018 → 2017, 5 seeds | AUC near 0.5 | shows the failure is the data, not the tree model |
| D4 | Reverse direction 2017 → 2018 (pure single source) | comparison | makes the symmetry claim fair |
| D5 | In-domain 2018 ceiling | AUC ≈ 0.99 | proves the model and labels are fine |
| D6 | Importance-weighted / target-recalibrated variant (stretch) | partial recovery | quantifies how much is threshold/calibration vs ranking |

D1–D3 reuse existing analysis code and need a small generalisation: both
`adversarial.py` and `feature_label.load_sample` read from
`data/processed/dataset.parquet` filtered by `dataset`, which will not contain
2018 under the isolation design. Add an optional extra-path argument
(`--data`/`path=` list) rather than moving 2018 into the main parquet.

## 7. Implementation plan

### 7.1 Files

| File | Change |
|---|---|
| `configs/transfer.yaml` | new: source spec (raw glob or sample path), fold dates, target, model block copied from `default.yaml` |
| `src/flowclassifier/transfer.py` | new: `build_source`, `load_target`, `drop_shared_hashes`, `run_transfer`, `per_day`, `per_family_auc`, `threshold_sweep`, `transfer_command` |
| `src/flowclassifier/cli.py` | add `transfer` subcommand |
| `src/flowclassifier/adversarial.py` | optional extra data path(s) |
| `src/flowclassifier/feature_label.py` | optional extra data path(s) |
| `scripts/run_transfer_suite.py` | new: T1 + reverse + diagnostics → `reports/transfer-2018-2017/summary.md` |
| `tests/test_transfer.py` | new |
| `docs/EXPERIMENTS.md` | RF-11, RF-12 rows and sections once numbers exist |
| `README.md` | short section + one row in the cross-dataset table |
| `docs/REPORT.md` | paragraph in the discussion |

Reuse, do not re-implement: `train.fit_random_forest`, `train._evaluate`,
`train._metrics_at`, `train._per_group`, `train.save_run`,
`ingest._configure`/`_p`, `schema.prepare_features`.

`_per_group` currently groups by dataset and original label. Add a day grouping
either as a new helper in `transfer.py` (preferred, keeps `train.py` stable) or
an optional `group_columns` argument.

### 7.2 CLI surface

```powershell
# build the isolated 2018 source from the existing 4M sample (arm S)
python -m src.flowclassifier.cli transfer --build-source --arm sample

# build from the raw CSVs instead (arm F, ~2 GB parquet, slower)
python -m src.flowclassifier.cli transfer --build-source --arm full

# the primary experiment
python -m src.flowclassifier.cli transfer --fold day --trees 150

# the degenerate-protocol fold and the reverse direction
python -m src.flowclassifier.cli transfer --fold time --trees 150
python -m src.flowclassifier.cli transfer --source cic-ids-2017 --target cic-ids-2018 --fold day

# diagnostics + report
python -m src.flowclassifier.cli transfer --diagnostics
python scripts/run_transfer_suite.py
```

### 7.3 What a run directory holds

```
runs/<stamp>_transfer_cic-ids-2018_to_cic-ids-2017_day/
  model.joblib            # forest + calibrator + frozen threshold + features
  transfer.json           # protocol, folds, leak audit, threshold sweep
  metrics.json            # target metrics at every operating point
  per_group.json          # by day, by family, incl. per-family AUC
  thresholds.json
  roc_curve.png           # target ROC (with the val-frozen point marked)
  pr_curve.png
  calibration.png
  feature_importance.csv
  run.json
```

Set `model_version` to the run directory name as today, so `FlowScorer`
loading and `eval-external` keep working unchanged.

### 7.4 Tests (`tests/test_transfer.py`)

Build synthetic 2018 CSVs into `tmp_path` (as `tests/test_external.py` does)
and assert:

1. dedup removes exact duplicates and keeps one row per hash;
2. the day fold assigns dates to train/val/test correctly, and the per-file
   fold is rejected or flagged when it yields a class-empty test split;
3. the anti-join removes the shared hashes and leaves a frame with none;
4. the frozen threshold equals the validation F1 threshold and is independent
   of target labels (score a permuted-label target: threshold unchanged,
   AUC ≈ 0.5);
5. the run directory contains every artefact listed above;
6. no 2017 row hash appears in the 2018 train or val frame.

## 8. Expected outcome

Prior, from the existing evidence: 2017 and 2018 share attack families and the
same testbed, so ranking should transfer better than UNSW (AUC 0.400–0.492),
but the 2017→2018 external check already showed flood families receiving
near-zero probabilities across years (DoS Hulk mean p 0.003, DDoS-HOIC 0.040
from a 2017-trained model), which suggests the reverse direction will also
mishandle the other year's floods.

Concrete expectation: **ROC-AUC 0.6–0.8, FPR well above 1% at the frozen
threshold, F1 low**, with shared DoS/DDoS families ranking better than
infiltration, web attacks and Heartbleed. That would place the result in row 3
of the §2 table: weak transfer, per-family analysis is the deliverable.

If instead AUC ≥ 0.90, the correct response is *not* to celebrate: the
adversarial validation should be re-run to make sure the target frame was not
contaminated, and the 2017↔UNSW LODO conclusion must be revisited as
"testbed-specific, not temporal".

## 9. Risks and threats to validity

| Risk | Impact | Mitigation |
|---|---|---|
| 2,217 shared hashes silently leak | inflates target metrics at the margin | anti-join + with/without table + test |
| 4M sample is file-balanced, not natural prevalence | model sees more DDoS/DoS mass than the real 2018 mix | arm F (full ingest) as robustness check; state it |
| 2018 chronological tail is attack-free | `split_time` analogue unusable as a test set | T2 reported as a methodological finding; use T1 |
| Validation day drives the frozen threshold | one reported F1 is not robust | threshold sensitivity table; oracle rows |
| Isotonic calibration trained on 2018 does not transport | probabilities compressed; F1 at frozen threshold near 0 | report Brier + AUC (threshold-free); oracle rows separate ranking from calibration |
| 2017 target is 83% benign (16.9% attacks) with heavy DoS family mass | overall AUC dominated by a few families | per-family AUC + shared-family aggregate |
| Families absent from 2018 training | guaranteed near-zero recall | call out in advance; exclude from the "transfer failure" claim |
| Near-duplicate flows across years | residual leak that hashing cannot catch | stated limitation |
| 2018 uses `- Attempted` labels too | label semantics differ subtly between years | both years map attempted → attack, consistent with the repo |
| Full ingest (~50–60 M rows) | ~2 GB parquet, 4–5 h fit if uncapped | `--max-train-rows`; 26 GB free disk is enough for ~2 GB |
| Disk pressure from clean+dedup+transfer parquets | could exhaust 26 GB free | write only the transfer parquet; delete intermediates after dedup |

## 10. Effort

| Step | Work | Compute |
|---|---|---|
| `transfer.py` + config + CLI + tests | ~2 h | — |
| Build source from 4M sample + audit | — | ~1 min |
| T1 fit (1.3 M rows, 150 trees) + eval on 1.7 M target | — | ~20 min |
| T2 fit + eval | — | ~20 min |
| Reverse direction + in-domain ceiling | — | ~40 min |
| D1–D3 diagnostics | — | ~10 min |
| Report, docs, README | ~1 h | — |
| Arm F (full ingest, capped at 3 M rows) | — | ~45 min |

Roughly half a day of wall clock, most of it waiting on the two forest fits.

## 11. Open questions to settle before coding

1. Source arm: start with the 4M sample (fast, already built) or go straight to
   the full raw ingest (faithful, ~2 GB and slower)?
2. Fold T1 validation day: 21 Feb (19.35% attacks, DDoS HOIC) as proposed, or
   16 Feb (29.52%, DoS Hulk)?
3. Scope control: headline transfer experiment only, or include D2–D4
   (sign flips, reverse direction, logistic baseline) in the first pass?
