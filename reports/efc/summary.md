# Energy-based Flow Classifier (EFC) experiment

This is an isolated experiment. It does not modify the Random Forest
pipeline or its artifacts. Every run writes a self-contained directory
under `experiments/efc/` (git-ignored) and a report under `reports/efc/`.

## Setup

- Model: single-class EFC trained on **benign flows only** (`efc` package,
  inverse Potts model, Pontes et al. 2021).
- Training sample: 100,000 benign flows, balanced across the source datasets.
- Evaluation sample: capped at 200,000 rows per dataset (the RF reference
  is scored on the same rows).
- Discretisation: 20 quantile bins; categorical column: `protocol`.
- Missing values: the Random Forest `-999` sentinel is replaced by the
  training-benign median per column before fitting and scoring.
- Threshold: 1% FPR on **source validation benign** energies. Attacks are
  never used to fit the model or choose the threshold.
- Score: empirical CDF of validation benign energies (monotone in energy,
  bounded to `[0, 1]`). It is a rank score, not a calibrated probability,
  so Brier scores and absolute values should not be read as probabilities.
- External: 400,000-row reservoir sample of the 4M CSE-CIC-IDS2018 sample.

## Results

Combined runs train on benign flows from both datasets. Date-window runs
fit on benign flows from the listed dates and test on other dates. LODO
runs train on the source dataset only and apply the source threshold
unchanged.

| Run | Test rows | Attacks | ROC-AUC | PR-AUC | F1 | Precision | Recall | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| combined time | 400,000 | 36,677 | 0.9125 | 0.6264 | 0.440 | 0.775 | 0.308 | 0.90% |
| combined day | 400,000 | 70,984 | 0.9561 | 0.8374 | 0.567 | 0.910 | 0.411 | 0.87% |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 1,072,532 | 289,549 | 0.8976 | 0.7113 | 0.262 | 0.848 | 0.155 | 1.03% |
| cic-ids-2017 only time | 200,000 | 23,638 | 0.9465 | 0.6253 | 0.253 | 0.685 | 0.155 | 0.95% |
| LODO cic-ids-2017 -> cic-unsw-nb15 | 200,000 | 14,112 | 0.3777 | 0.0547 | 0.093 | 0.052 | 0.489 | 68.36% |
| LODO cic-unsw-nb15 -> cic-ids-2017 | 200,000 | 56,872 | 0.3843 | 0.2201 | 0.254 | 0.209 | 0.326 | 49.09% |

## Comparison with the supervised RF

Both models use the same test rows and their own validation-selected
threshold. The RF reference is not retuned for this table.

| Run | EFC ROC-AUC | EFC F1 | RF ROC-AUC | RF F1 |
|---|---:|---:|---:|---:|
| combined time | 0.9125 | 0.440 | 0.9973 | 0.906 |
| combined day | 0.9561 | 0.567 | 0.9685 | 0.888 |

## In-domain detail

| Run | Dataset | Rows | Attacks | ROC-AUC | F1 | Recall | FPR |
|---|---|---:|---:|---:|---:|---:|---:|
| combined time | cic-ids-2017 | 200,000 | 23,638 | 0.9615 | 0.545 | 0.423 | 1.73% |
| combined time | cic-unsw-nb15 | 200,000 | 13,039 | 0.8378 | 0.176 | 0.098 | 0.13% |
| combined day | cic-ids-2017 | 200,000 | 56,872 | 0.9599 | 0.632 | 0.483 | 1.80% |
| combined day | cic-unsw-nb15 | 200,000 | 14,112 | 0.9139 | 0.214 | 0.123 | 0.16% |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | cic-ids-2017 | 1,072,532 | 289,549 | 0.8976 | 0.262 | 0.155 | 1.03% |
| cic-ids-2017 only time | cic-ids-2017 | 200,000 | 23,638 | 0.9465 | 0.253 | 0.155 | 0.95% |
| LODO cic-ids-2017 -> cic-unsw-nb15 | cic-unsw-nb15 | 200,000 | 14,112 | 0.3777 | 0.093 | 0.489 | 68.36% |
| LODO cic-unsw-nb15 -> cic-ids-2017 | cic-ids-2017 | 200,000 | 56,872 | 0.3843 | 0.254 | 0.326 | 49.09% |

## Date-window runs: per-day test results

| Run | Date | Rows | Attacks | ROC-AUC | F1 | Recall | FPR |
|---|---|---:|---:|---:|---:|---:|---:|
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 2017-07-04 | 6,972 | 6,972 | n/a | 0.773 | 0.630 | 0.00% |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 2017-07-05 | 459,363 | 177,067 | 0.8702 | 0.072 | 0.038 | 1.02% |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 2017-07-06 | 259,882 | 6,875 | 0.5655 | 0.098 | 0.071 | 1.01% |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 2017-07-07 | 346,315 | 98,635 | 0.9634 | 0.495 | 0.337 | 1.07% |

## External CSE-CIC-IDS2018

The source threshold is the 1% FPR point on the source validation benign
flows. The last column re-thresholds on the target at 1% FPR as an oracle
upper bound; labels are never used to fit the model.

| Run | AUC | PR-AUC | F1 | Recall | FPR @ source threshold | Recall @ 1% target FPR |
|---|---:|---:|---:|---:|---:|---:|
| combined time | 0.5639 | 0.0598 | 0.039 | 0.047 | 7.79% | 0.007 |
| combined day | 0.5550 | 0.0587 | 0.048 | 0.059 | 8.15% | 0.010 |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | 0.6133 | 0.1065 | 0.073 | 0.097 | 9.11% | 0.089 |
| cic-ids-2017 only time | 0.5582 | 0.0821 | 0.090 | 0.091 | 5.53% | 0.082 |
| LODO cic-ids-2017 -> cic-unsw-nb15 | 0.6307 | 0.0958 | 0.089 | 0.097 | 6.43% | 0.084 |
| LODO cic-unsw-nb15 -> cic-ids-2017 | 0.4725 | 0.0483 | 0.135 | 0.782 | 57.68% | 0.000 |

## Chronological per-family recall

| Label | Rows | Recall |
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
| Infiltration - Attempted | 1 | 0.000 |
| SSH-Patator | 1 | 0.000 |

## External 2018 by file (chronological model)

| File | Rows | Attacks | ROC-AUC | Recall | FPR |
|---|---:|---:|---:|---:|---:|
| Botnet-Friday-02-03-2018.csv | 39,987 | 891 | 0.6446 | 0.003 | 8.45% |
| Bruteforce-Wednesday-14-02-2018.csv | 40,217 | 1,902 | 0.2306 | 0.000 | 7.36% |
| DDoS1-Tuesday-20-02-2018.csv | 40,137 | 1,965 | 0.9204 | 0.508 | 7.95% |
| DDoS2-Wednesday-21-02-2018.csv | 40,046 | 6,238 | 0.6386 | 0.000 | 7.53% |
| DoS1-Thursday-15-02-2018.csv | 39,735 | 274 | 0.7253 | 0.073 | 7.10% |
| DoS2-Friday-16-02-2018.csv | 40,011 | 10,344 | 0.5439 | 0.001 | 7.21% |
| Infil1-Wednesday-28-02-2018.csv | 40,049 | 269 | 0.2172 | 0.007 | 8.09% |
| Infil2-Thursday-01-03-2018.csv | 39,881 | 260 | 0.1823 | 0.015 | 8.74% |
| Web1-Thursday-22-02-2018.csv | 40,084 | 0 | n/a | 0.000 | 7.53% |
| Web2-Friday-23-02-2018.csv | 39,853 | 2 | 0.7843 | 0.500 | 7.76% |

## Run directories

| Run | Artifact |
|---|---|
| combined time | `experiments/efc/20261206-181414_efc_time` |
| combined day | `experiments/efc/20261206-182846_efc_day` |
| dates 07-03+07-04 -> 07-05+07-06+07-07 + train attacks | `experiments/efc/20261208-193714_efc_time_cic-ids-2017_to_cic-ids-2017_dates_2017-07-03+2017-07-04_to_2017-07-05+2017-07-06+2017-07-07` |
| cic-ids-2017 only time | `experiments/efc/20261208-182859_efc_time_cic-ids-2017_to_cic-ids-2017` |
| LODO cic-ids-2017 -> cic-unsw-nb15 | `experiments/efc/20261206-182506_efc_day_cic-ids-2017_to_cic-unsw-nb15` |
| LODO cic-unsw-nb15 -> cic-ids-2017 | `experiments/efc/20261206-182020_efc_day_cic-unsw-nb15_to_cic-ids-2017` |

## Reading the results

- In-domain temporal ranking is decent (ROC-AUC 0.89-0.91) but well below
  the supervised Random Forest (0.997). At a fixed 1% FPR the EFC recall is
  only about 31%, because most attack families sit close to the benign
  density.
- The cross-day combined model fares better (ROC-AUC 0.956), but its UNSW
  recall is still low (0.123) and it alarms on 8.2% of external 2018 benign
  flows. This is domain shift, not a thresholding problem.
- LODO anti-generalises: both folds fall below ROC-AUC 0.5 and, at the
  source threshold, flag 49-68% of target benign flows. A benign-density
  model transfers even worse than the supervised Random Forest across
  datasets.
- On 2018 the EFC is near chance (AUC 0.47-0.63). DDoS-LOIC-HTTP is the
  only family with meaningful recall (0.51); Hulk, HOIC, brute force and
  infiltration are not. The 2017-only model transfers best (AUC 0.631),
  which suggests that mixing two domains blurs the benign density.
- Date-window runs fit on the listed benign days and test on later days
  plus attacks from the fit days. Their per-day table shows that the
  aggregate is dominated by whichever family is most frequent on the test
  days (DDoS on Friday, DoS on Wednesday), so read it alongside the
  per-family breakdown.
- These results reproduce the published EFC weaknesses on Portscan,
  reconnaissance and web attacks. They do **not** reproduce the published
  0.86 AUROC because that protocol used a random split, while this one is
  chronological, cross-day and cross-dataset.

## Reproduce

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
