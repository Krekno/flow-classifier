# Energy-based Flow Classifier (EFC) experiment

- Model: `efc` single-class, trained on benign flows only
- Split: `split_day`
- Train datasets: `['cic-unsw-nb15']`, eval datasets: `['cic-ids-2017']`
- Training benign rows: 100,000
- Energy bins: 20, pseudocount quantile: 0.99
- Threshold: 0.9900 (validation benign at 1.00% FPR)
- EFC internal cutoff: 1672.1182
- Fit time: 212.2s

## Validation (threshold selection)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 0.9900 | 0.762 | 0.349 | 0.479 | 1.00% | 0.9428 | 0.6461 |

## Test

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| EFC | 0.9900 | 0.209 | 0.326 | 0.254 | 49.09% | 0.3843 | 0.2201 |

## Test by dataset

| Dataset | Rows | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| cic-ids-2017 | 200,000 | 0.326 | 0.254 | 49.09% | 0.3843 |

## Test by family

| Family | Rows | Attack rows | Recall | FPR | Mean score |
|---|---:|---:|---:|---:|---:|
| BENIGN | 143,128 | 0 | — | 49.09% | — |
| DDoS | 54,909 | 54,909 | 0.329 | — | 0.975 |
| Portscan | 903 | 903 | 0.070 | — | 0.946 |
| Botnet - Attempted | 662 | 662 | 0.000 | — | 0.971 |
| Botnet | 398 | 398 | 1.000 | — | 1.000 |

## External: CSE-CIC-IDS2018

- Rows: 400,000 (22,145 attacks)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| source 0.9900 | 0.074 | 0.782 | 0.135 | 57.68% | 0.4725 | 0.0483 |
| oracle 1.0000 | 0.000 | 0.000 | 0.000 | 4.80% | 0.4725 | 0.0483 |

### External by file

| File | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Bruteforce-Wednesday-14-02-2018.csv | 40,217 | 1,902 | 0.289 | 0.042 | 61.69% | 0.1386 |
| DDoS1-Tuesday-20-02-2018.csv | 40,137 | 1,965 | 0.005 | 0.001 | 59.21% | 0.1693 |
| Web1-Thursday-22-02-2018.csv | 40,084 | 0 | 0.000 | 0.000 | 56.61% | — |
| Infil1-Wednesday-28-02-2018.csv | 40,049 | 269 | 0.059 | 0.001 | 56.62% | 0.1956 |
| DDoS2-Wednesday-21-02-2018.csv | 40,046 | 6,238 | 0.989 | 0.384 | 58.32% | 0.6278 |
| DoS2-Friday-16-02-2018.csv | 40,011 | 10,344 | 0.933 | 0.516 | 58.68% | 0.4792 |
| Botnet-Friday-02-03-2018.csv | 39,987 | 891 | 0.998 | 0.079 | 52.96% | 0.7404 |
| Infil2-Thursday-01-03-2018.csv | 39,881 | 260 | 0.027 | 0.001 | 53.57% | 0.1902 |
| Web2-Friday-23-02-2018.csv | 39,853 | 2 | 0.000 | 0.000 | 56.62% | 0.2371 |
| DoS1-Thursday-15-02-2018.csv | 39,735 | 274 | 0.091 | 0.002 | 63.07% | 0.1284 |

### External by label

| Label | Rows | Attack share | Recall / alarm rate |
|---|---:|---:|---:|
| BENIGN | 377,855 | 0.0% | FPR 57.68% |
| DoS Hulk | 9,798 | 100.0% | 0.985 |
| DDoS-HOIC | 6,229 | 100.0% | 0.990 |
| DDoS-LOIC-HTTP | 1,960 | 100.0% | 0.003 |
| FTP-BruteForce - Attempted | 1,813 | 100.0% | 0.000 |
| Botnet Ares | 889 | 100.0% | 1.000 |
| SSH-BruteForce | 633 | 100.0% | 0.869 |
| Infiltration - NMAP Portscan | 527 | 100.0% | 0.044 |

## Notes

- EFC is a benign-only anomaly detector; it is complementary to the supervised RF.
- The threshold is chosen on validation benign flows, never on attacks.
- Scores are the empirical CDF of validation benign energies, not calibrated
  probabilities, so Brier scores and absolute score values are not interpretable.
- The external block uses the 4M 2018 sample built with `sample-external`.
