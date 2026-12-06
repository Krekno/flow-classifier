# External evaluation: CSE-CIC-IDS-2018

- Rows: 4,000,000
- Attacks: 221,769 (5.54%)
- Files: 10
- Dates: 2018-02-14 to 2018-03-03
- Sampling: 400,000 reservoir-sampled rows per file, so file composition
  is balanced rather than the natural prevalence of the raw dataset.

## At the model's own threshold

| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| 20261205-230903_rf_time | 0.464 | 0.899 | 0.109 | 0.194 | 0.07% | 0.7467 | 0.2760 |
| 20261205-233503_rf_day | 0.336 | 0.256 | 0.354 | 0.297 | 6.02% | 0.6538 | 0.1401 |
| 20261205-234437_lodo_cic-unsw-nb15_to_cic-ids-2017 | 0.385 | 0.000 | 0.000 | 0.000 | 0.00% | 0.3284 | 0.0431 |
| 20261205-235501_lodo_cic-ids-2017_to_cic-unsw-nb15 | 0.500 | 0.417 | 0.359 | 0.386 | 2.94% | 0.7013 | 0.2678 |

## At 1% FPR on 2018 (threshold fitted on this sample; oracle)

| Model | Threshold | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| 20261205-230903_rf_time | 0.098 | 0.618 | 0.199 | 0.301 | 0.72% |
| 20261205-233503_rf_day | 0.373 | 0.518 | 0.003 | 0.005 | 0.01% |
| 20261205-234437_lodo_cic-unsw-nb15_to_cic-ids-2017 | 0.132 | 0.008 | 0.001 | 0.001 | 0.57% |
| 20261205-235501_lodo_cic-ids-2017_to_cic-unsw-nb15 | 0.714 | 0.653 | 0.196 | 0.302 | 0.61% |

## Per file: 20261205-230903_rf_time

| File | Rows | Attacks | ROC-AUC | F1 | FPR | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Botnet-Friday-02-03-2018.csv | 400,000 | 9,146 | 0.9309 | 0.004 | 0.08% | 0.002 |
| Bruteforce-Wednesday-14-02-2018.csv | 400,000 | 19,474 | 0.9889 | 0.800 | 0.07% | 0.676 |
| DDoS1-Tuesday-20-02-2018.csv | 400,000 | 19,084 | 0.9963 | 0.000 | 0.06% | 0.000 |
| DDoS2-Wednesday-21-02-2018.csv | 400,000 | 62,396 | 0.8651 | 0.000 | 0.06% | 0.000 |
| DoS1-Thursday-15-02-2018.csv | 400,000 | 2,774 | 0.9727 | 0.326 | 0.08% | 0.216 |
| DoS2-Friday-16-02-2018.csv | 400,000 | 103,403 | 0.5679 | 0.104 | 0.07% | 0.055 |
| Infil1-Wednesday-28-02-2018.csv | 400,000 | 3,010 | 0.9832 | 0.869 | 0.06% | 0.834 |
| Infil2-Thursday-01-03-2018.csv | 400,000 | 2,451 | 0.9843 | 0.870 | 0.07% | 0.861 |
| Web1-Thursday-22-02-2018.csv | 400,000 | 12 | 0.7586 | 0.000 | 0.07% | 0.000 |
| Web2-Friday-23-02-2018.csv | 400,000 | 19 | 0.8602 | 0.000 | 0.09% | 0.000 |

## Per label: 20261205-230903_rf_time

| Label | Rows | Attack share | Mean p | Alarm rate |
|---|---:|---:|---:|---:|
| BENIGN | 3,778,231 | 0.0% | 0.012 | 0.07% |
| DoS Hulk | 97,703 | 100.0% | 0.003 | 0.00% |
| DDoS-HOIC | 62,284 | 100.0% | 0.040 | 0.00% |
| DDoS-LOIC-HTTP | 19,028 | 100.0% | 0.376 | 0.00% |
| FTP-BruteForce - Attempted | 18,857 | 100.0% | 0.617 | 100.00% |
| Botnet Ares | 9,128 | 100.0% | 0.050 | 0.00% |
| SSH-BruteForce | 6,315 | 100.0% | 0.061 | 0.00% |
| Infiltration - NMAP Portscan | 5,440 | 100.0% | 0.645 | 84.94% |
| DoS GoldenEye | 1,641 | 100.0% | 0.120 | 0.00% |
| DoS Slowloris | 621 | 100.0% | 0.736 | 96.62% |
| DoS GoldenEye - Attempted | 335 | 100.0% | 0.036 | 0.00% |
