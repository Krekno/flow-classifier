# Energy-based Flow Classifier (EFC) experiment

- Model: `efc` single-class, trained on benign flows only
- Split: `split_day`
- Train datasets: `all`, eval datasets: `all`
- Training benign rows: 100,000
- Energy bins: 20, pseudocount quantile: 0.99
- Threshold: 0.9900 (validation benign at 1.00% FPR)
- EFC internal cutoff: 1593.2265
- Fit time: 127.3s

## Validation (threshold selection)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 0.9900 | 0.376 | 0.096 | 0.152 | 1.00% | 0.7569 | 0.2166 |

## Test

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| EFC | 0.9900 | 0.910 | 0.411 | 0.567 | 0.87% | 0.9561 | 0.8374 |
| RF (reference) | 0.3356 | 0.802 | 0.993 | 0.888 | 5.27% | 0.9685 | 0.8089 |

## Test by dataset

| Dataset | Rows | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| cic-ids-2017 | 200,000 | 0.483 | 0.632 | 1.80% | 0.9599 |
| cic-unsw-nb15 | 200,000 | 0.123 | 0.214 | 0.16% | 0.9139 |

## Test by family

| Family | Rows | Attack rows | Recall | FPR | Mean score |
|---|---:|---:|---:|---:|---:|
| Benign | 185,888 | 0 | — | 0.16% | — |
| BENIGN | 143,128 | 0 | — | 1.80% | — |
| DDoS | 54,909 | 54,909 | 0.499 | — | 0.981 |
| Exploits | 5,551 | 5,551 | 0.203 | — | 0.905 |
| Fuzzers | 4,397 | 4,397 | 0.064 | — | 0.819 |
| Reconnaissance | 2,104 | 2,104 | 0.006 | — | 0.806 |
| Portscan | 903 | 903 | 0.049 | — | 0.810 |
| Generic | 787 | 787 | 0.230 | — | 0.918 |
| DoS | 756 | 756 | 0.149 | — | 0.888 |
| Botnet - Attempted | 662 | 662 | 0.000 | — | 0.723 |
| Botnet | 398 | 398 | 0.025 | — | 0.957 |
| Shellcode | 298 | 298 | 0.007 | — | 0.809 |
| Analysis | 93 | 93 | 0.011 | — | 0.938 |
| Backdoor | 83 | 83 | 0.048 | — | 0.830 |
| Worms | 43 | 43 | 0.163 | — | 0.842 |

## External: CSE-CIC-IDS2018

- Rows: 400,000 (22,145 attacks)

| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| source 0.9900 | 0.041 | 0.059 | 0.048 | 8.15% | 0.5550 | 0.0587 |
| oracle 0.9990 | 0.057 | 0.010 | 0.018 | 1.00% | 0.5550 | 0.0587 |

### External by file

| File | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Bruteforce-Wednesday-14-02-2018.csv | 40,217 | 1,902 | 0.000 | 0.000 | 7.64% | 0.2293 |
| DDoS1-Tuesday-20-02-2018.csv | 40,137 | 1,965 | 0.627 | 0.389 | 8.23% | 0.9273 |
| Web1-Thursday-22-02-2018.csv | 40,084 | 0 | 0.000 | 0.000 | 8.12% | — |
| Infil1-Wednesday-28-02-2018.csv | 40,049 | 269 | 0.015 | 0.002 | 8.07% | 0.2669 |
| DDoS2-Wednesday-21-02-2018.csv | 40,046 | 6,238 | 0.000 | 0.000 | 8.08% | 0.6279 |
| DoS2-Friday-16-02-2018.csv | 40,011 | 10,344 | 0.001 | 0.002 | 7.44% | 0.5237 |
| Botnet-Friday-02-03-2018.csv | 39,987 | 891 | 0.003 | 0.001 | 8.53% | 0.6953 |
| Infil2-Thursday-01-03-2018.csv | 39,881 | 260 | 0.019 | 0.003 | 8.72% | 0.2200 |
| Web2-Friday-23-02-2018.csv | 39,853 | 2 | 0.500 | 0.001 | 8.55% | 0.7736 |
| DoS1-Thursday-15-02-2018.csv | 39,735 | 274 | 0.175 | 0.028 | 7.90% | 0.7703 |

### External by label

| Label | Rows | Attack share | Recall / alarm rate |
|---|---:|---:|---:|
| BENIGN | 377,855 | 0.0% | FPR 8.15% |
| DoS Hulk | 9,798 | 100.0% | 0.001 |
| DDoS-HOIC | 6,229 | 100.0% | 0.000 |
| DDoS-LOIC-HTTP | 1,960 | 100.0% | 0.629 |
| FTP-BruteForce - Attempted | 1,813 | 100.0% | 0.000 |
| Botnet Ares | 889 | 100.0% | 0.003 |
| SSH-BruteForce | 633 | 100.0% | 0.000 |
| Infiltration - NMAP Portscan | 527 | 100.0% | 0.015 |

## Notes

- EFC is a benign-only anomaly detector; it is complementary to the supervised RF.
- The threshold is chosen on validation benign flows, never on attacks.
- Scores are the empirical CDF of validation benign energies, not calibrated
  probabilities, so Brier scores and absolute score values are not interpretable.
- The external block uses the 4M 2018 sample built with `sample-external`.
