# Energy-based Flow Classifier (EFC) experiment

- Model: `efc` single-class, trained on benign flows only
- Split: `split_day`
- Train datasets: `['cic-ids-2017']`, eval datasets: `['cic-unsw-nb15']`
- Training benign rows: 100,000
- Energy bins: 20, pseudocount quantile: 0.99
- Threshold: 0.9900 (validation benign at 1.00% FPR)
- EFC internal cutoff: 1606.6089
- Fit time: 230.0s

## Validation (threshold selection)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 0.9900 | 0.179 | 0.063 | 0.094 | 1.00% | 0.6012 | 0.0604 |

## Test

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| EFC | 0.9900 | 0.052 | 0.489 | 0.093 | 68.36% | 0.3777 | 0.0547 |

## Test by dataset

| Dataset | Rows | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| cic-unsw-nb15 | 200,000 | 0.489 | 0.093 | 68.36% | 0.3777 |

## Test by family

| Family | Rows | Attack rows | Recall | FPR | Mean score |
|---|---:|---:|---:|---:|---:|
| Benign | 185,888 | 0 | — | 68.36% | — |
| Exploits | 5,551 | 5,551 | 0.545 | — | 0.967 |
| Fuzzers | 4,397 | 4,397 | 0.415 | — | 0.929 |
| Reconnaissance | 2,104 | 2,104 | 0.483 | — | 0.963 |
| Generic | 787 | 787 | 0.475 | — | 0.911 |
| DoS | 756 | 756 | 0.515 | — | 0.953 |
| Shellcode | 298 | 298 | 0.443 | — | 0.896 |
| Analysis | 93 | 93 | 0.892 | — | 0.994 |
| Backdoor | 83 | 83 | 0.410 | — | 0.960 |
| Worms | 43 | 43 | 0.581 | — | 0.960 |

## External: CSE-CIC-IDS2018

- Rows: 400,000 (22,145 attacks)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| source 0.9900 | 0.081 | 0.097 | 0.089 | 6.43% | 0.6307 | 0.0958 |
| oracle 0.9978 | 0.329 | 0.084 | 0.134 | 1.00% | 0.6307 | 0.0958 |

### External by file

| File | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Bruteforce-Wednesday-14-02-2018.csv | 40,217 | 1,902 | 0.009 | 0.009 | 4.72% | 0.3108 |
| DDoS1-Tuesday-20-02-2018.csv | 40,137 | 1,965 | 0.975 | 0.650 | 5.28% | 0.9916 |
| Web1-Thursday-22-02-2018.csv | 40,084 | 0 | 0.000 | 0.000 | 8.39% | — |
| Infil1-Wednesday-28-02-2018.csv | 40,049 | 269 | 0.093 | 0.016 | 7.23% | 0.3267 |
| DDoS2-Wednesday-21-02-2018.csv | 40,046 | 6,238 | 0.000 | 0.000 | 5.78% | 0.5555 |
| DoS2-Friday-16-02-2018.csv | 40,011 | 10,344 | 0.001 | 0.002 | 4.60% | 0.7295 |
| Botnet-Friday-02-03-2018.csv | 39,987 | 891 | 0.000 | 0.000 | 6.94% | 0.6602 |
| Infil2-Thursday-01-03-2018.csv | 39,881 | 260 | 0.046 | 0.007 | 7.54% | 0.2640 |
| Web2-Friday-23-02-2018.csv | 39,853 | 2 | 0.000 | 0.000 | 8.00% | 0.4732 |
| DoS1-Thursday-15-02-2018.csv | 39,735 | 274 | 0.631 | 0.139 | 5.17% | 0.9176 |

### External by label

| Label | Rows | Attack share | Recall / alarm rate |
|---|---:|---:|---:|
| BENIGN | 377,855 | 0.0% | FPR 6.43% |
| DoS Hulk | 9,798 | 100.0% | 0.001 |
| DDoS-HOIC | 6,229 | 100.0% | 0.000 |
| DDoS-LOIC-HTTP | 1,960 | 100.0% | 0.977 |
| FTP-BruteForce - Attempted | 1,813 | 100.0% | 0.000 |
| Botnet Ares | 889 | 100.0% | 0.000 |
| SSH-BruteForce | 633 | 100.0% | 0.027 |
| Infiltration - NMAP Portscan | 527 | 100.0% | 0.068 |

## Notes

- EFC is a benign-only anomaly detector; it is complementary to the supervised RF.
- The threshold is chosen on validation benign flows, never on attacks.
- Scores are the empirical CDF of validation benign energies, not calibrated
  probabilities, so Brier scores and absolute score values are not interpretable.
- The external block uses the 4M 2018 sample built with `sample-external`.
