# Energy-based Flow Classifier (EFC) experiment

- Model: `efc` single-class, trained on benign flows only
- Fit dates (benign only): `2017-07-03, 2017-07-04`
- Calibration: `holdout`, 15% benign holdout
- Test dates: `2017-07-05, 2017-07-06, 2017-07-07`, plus attacks from the fit dates
- Training benign rows: 100,000
- Energy bins: 20, pseudocount quantile: 0.99
- Threshold: 0.9900 (validation benign at 1.00% FPR)
- EFC internal cutoff: 1586.2842
- Fit time: 290.8s

## Validation (threshold selection)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 0.9900 | — | — | — | 1.00% | — | — |

_Validation contains benign flows only; precision and recall are undefined, so the row shows the 1% FPR calibration point._

## Test

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| EFC | 0.9900 | 0.848 | 0.155 | 0.262 | 1.03% | 0.8976 | 0.7113 |

## Test by dataset

| Dataset | Rows | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| cic-ids-2017 | 1,072,532 | 0.155 | 0.262 | 1.03% | 0.8976 |

## Test by date

| Date | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 2017-07-04 | 6,972 | 6,972 | 0.630 | 0.773 | 0.00% | — |
| 2017-07-05 | 459,363 | 177,067 | 0.038 | 0.072 | 1.02% | 0.8702 |
| 2017-07-06 | 259,882 | 6,875 | 0.071 | 0.098 | 1.01% | 0.5655 |
| 2017-07-07 | 346,315 | 98,635 | 0.337 | 0.495 | 1.07% | 0.9634 |

## Test by family

| Family | Rows | Attack rows | Recall | FPR | Mean score |
|---|---:|---:|---:|---:|---:|
| BENIGN | 782,983 | 0 | — | 1.03% | — |
| DoS Hulk | 158,449 | 158,449 | 0.004 | — | 0.863 |
| DDoS | 95,144 | 95,144 | 0.348 | — | 0.971 |
| DoS GoldenEye | 7,567 | 7,567 | 0.389 | — | 0.969 |
| Infiltration - Portscan | 4,738 | 4,738 | 0.089 | — | 0.540 |
| FTP-Patator | 3,972 | 3,972 | 0.994 | — | 0.996 |
| DoS Slowloris | 3,592 | 3,592 | 0.582 | — | 0.923 |
| DoS Slowhttptest - Attempted | 3,361 | 3,361 | 0.109 | — | 0.906 |
| SSH-Patator | 2,961 | 2,961 | 0.149 | — | 0.986 |
| DoS Slowhttptest | 1,730 | 1,730 | 0.399 | — | 0.954 |
| DoS Slowloris - Attempted | 1,705 | 1,705 | 0.030 | — | 0.912 |
| Portscan | 1,572 | 1,572 | 0.004 | — | 0.791 |
| Web Attack - Brute Force - Attempted | 1,292 | 1,292 | 0.046 | — | 0.679 |
| Botnet - Attempted | 1,183 | 1,183 | 0.002 | — | 0.677 |
| Botnet | 736 | 736 | 0.200 | — | 0.945 |
| Web Attack - XSS - Attempted | 655 | 655 | 0.000 | — | 0.672 |
| DoS Hulk - Attempted | 575 | 575 | 0.003 | — | 0.846 |
| DoS GoldenEye - Attempted | 77 | 77 | 0.000 | — | 0.761 |
| Web Attack - Brute Force | 73 | 73 | 0.000 | — | 0.851 |
| Infiltration - Attempted | 45 | 45 | 0.089 | — | 0.644 |
| Infiltration | 36 | 36 | 0.056 | — | 0.893 |
| SSH-Patator - Attempted | 27 | 27 | 0.000 | — | 0.840 |
| Web Attack - XSS | 18 | 18 | 0.000 | — | 0.676 |
| Web Attack - SQL Injection | 13 | 13 | 0.000 | — | 0.840 |
| FTP-Patator - Attempted | 12 | 12 | 0.000 | — | 0.922 |

## External: CSE-CIC-IDS2018

- Rows: 400,000 (22,145 attacks)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| source 0.9900 | 0.059 | 0.097 | 0.073 | 9.11% | 0.6133 | 0.1065 |
| oracle 0.9981 | 0.342 | 0.089 | 0.141 | 1.00% | 0.6133 | 0.1065 |

### External by file

| File | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Bruteforce-Wednesday-14-02-2018.csv | 40,217 | 1,902 | 0.003 | 0.003 | 5.25% | 0.2863 |
| DDoS1-Tuesday-20-02-2018.csv | 40,137 | 1,965 | 0.988 | 0.633 | 5.85% | 0.9961 |
| Web1-Thursday-22-02-2018.csv | 40,084 | 0 | 0.000 | 0.000 | 12.37% | — |
| Infil1-Wednesday-28-02-2018.csv | 40,049 | 269 | 0.097 | 0.010 | 11.88% | 0.3195 |
| DDoS2-Wednesday-21-02-2018.csv | 40,046 | 6,238 | 0.000 | 0.000 | 6.97% | 0.5934 |
| DoS2-Friday-16-02-2018.csv | 40,011 | 10,344 | 0.001 | 0.002 | 5.31% | 0.6686 |
| Botnet-Friday-02-03-2018.csv | 39,987 | 891 | 0.000 | 0.000 | 11.48% | 0.7040 |
| Infil2-Thursday-01-03-2018.csv | 39,881 | 260 | 0.054 | 0.006 | 11.99% | 0.2606 |
| Web2-Friday-23-02-2018.csv | 39,853 | 2 | 0.000 | 0.000 | 12.41% | 0.5790 |
| DoS1-Thursday-15-02-2018.csv | 39,735 | 274 | 0.573 | 0.112 | 6.00% | 0.8924 |

### External by label

| Label | Rows | Attack share | Recall / alarm rate |
|---|---:|---:|---:|
| BENIGN | 377,855 | 0.0% | FPR 9.11% |
| DoS Hulk | 9,798 | 100.0% | 0.001 |
| DDoS-HOIC | 6,229 | 100.0% | 0.000 |
| DDoS-LOIC-HTTP | 1,960 | 100.0% | 0.991 |
| FTP-BruteForce - Attempted | 1,813 | 100.0% | 0.000 |
| Botnet Ares | 889 | 100.0% | 0.000 |
| SSH-BruteForce | 633 | 100.0% | 0.009 |
| Infiltration - NMAP Portscan | 527 | 100.0% | 0.074 |

## Notes

- EFC is a benign-only anomaly detector; it is complementary to the supervised RF.
- The threshold is chosen on validation benign flows, never on attacks.
- Scores are the empirical CDF of validation benign energies, not calibrated
  probabilities, so Brier scores and absolute score values are not interpretable.
- The external block uses the 4M 2018 sample built with `sample-external`.
