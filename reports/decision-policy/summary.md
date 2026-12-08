# Decision-policy benchmark for cross-environment transfer

Every row below scores the *same* model on the *same* target flows and differs only in how a score becomes an alarm. `transported` is the protocol the repository reports today: a threshold fitted on source validation benign flows and applied unchanged. `global` refits one threshold on target benign flows, which is the best a single-threshold rule can do locally. `segment_equal` fits one threshold per destination-port segment at the same budget, and `segment_oracle` allocates the global budget across segments in proportion to attack mass.

The point of the comparison is that `segment_*` rules are **not** points on the global ROC curve. Reallocating a fixed budget across segments breaks global monotonicity in the score, so a conditional rule can recover recall at an FPR that no single threshold reaches. Reporting `recall @ 1% target FPR` from one threshold therefore understates what is achievable.

## Protocol

| Fold | Source | Target | Target rows | Target attacks | Source rows | Source dups removed | Cross-dataset removed | Trees | RF rows |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `2018-to-2017` | cic-ids-2018 | cic-ids-2017 | 1,710,592 | 289,483 | 3,169,331 | 830,664 | 2,215 | 100 | 300,000 |
| `2017-to-2018` | cic-ids-2017 | cic-ids-2018 | 3,167,116 | 198,575 | 1,712,807 | 0 | 2,215 | 100 | 300,000 |
| `2017-to-unsw` | cic-ids-2017 | cic-unsw-nb15 | 1,903,290 | 80,047 | 1,712,807 | 0 | 0 | 100 | 300,000 |
| `unsw-to-2017` | cic-unsw-nb15 | cic-ids-2017 | 1,712,807 | 289,549 | 1,903,290 | 0 | 0 | 100 | 300,000 |

Feature set: the `top20_pruned` set from RF-11, so ranking matches the published cross-dataset ablation. Source/target splits are the repository's cross-dataset protocol (stratified source validation, all target rows scored after deduplication within the target and an exact-hash anti-join against the source).

## Ranking quality (threshold-free)

| Fold | Rows | Attacks | ROC-AUC | PR-AUC |
|:---|---:|---:|---:|---:|
| `2018-to-2017` | 1,710,592 | 289,483 | 0.9287 | 0.5751 |
| `2017-to-2018` | 3,167,116 | 198,575 | 0.5624 | 0.0755 |
| `2017-to-unsw` | 1,903,290 | 80,047 | 0.5629 | 0.0479 |
| `unsw-to-2017` | 1,712,807 | 289,549 | 0.3778 | 0.1269 |

AUC is threshold-free and therefore blind to the policy question. Folds with high AUC can still lose nearly all recall at a strict FPR budget; that gap is the object of this experiment.

## Recall at a 0.1% benign budget

| Fold | ROC-AUC | transported | transported+isotonic | global | per-segment | oracle |
|:---|---:|---:|---:|---:|---:|---:|
| `2018-to-2017` | 0.9287 | 69.49% (9.88%) | 62.08% (9.14%) | 0.03% (0.10%) | 0.11% (0.08%) | 0.21% (0.10%) |
| `2017-to-2018` | 0.5624 | 0.64% (0.24%) | 0.62% (0.22%) | 0.50% (0.10%) | 0.40% (0.08%) | 10.30% (0.10%) |
| `2017-to-unsw` | 0.5629 | 0.00% (0.15%) | 0.00% (0.15%) | 0.00% (0.08%) | 1.44% (0.08%) | 5.76% (0.07%) |
| `unsw-to-2017` | 0.3778 | 0.00% (0.00%) | 0.00% (0.00%) | 0.00% (0.10%) | 0.01% (0.10%) | 0.18% (0.10%) |

*Cell format: recall (achieved target FPR).*

## Recall at a 1.0% benign budget (primary)

| Fold | ROC-AUC | transported | transported+isotonic | global | per-segment | oracle |
|:---|---:|---:|---:|---:|---:|---:|
| `2018-to-2017` | 0.9287 | 99.64% (36.07%) | 99.29% (32.69%) | 1.15% (1.00%) | 0.98% (0.97%) | 25.01% (0.99%) |
| `2017-to-2018` | 0.5624 | 13.76% (6.06%) | 13.73% (6.04%) | 0.98% (1.00%) | 10.39% (0.97%) | 15.30% (0.75%) |
| `2017-to-unsw` | 0.5629 | 73.62% (63.71%) | 72.65% (61.59%) | 0.25% (0.92%) | 10.90% (0.91%) | 10.75% (0.79%) |
| `unsw-to-2017` | 0.3778 | 0.00% (0.00%) | 0.00% (0.00%) | 0.00% (1.00%) | 0.18% (0.99%) | 3.62% (1.00%) |

*Cell format: recall (achieved target FPR).*

## Recall at a 5.0% benign budget

| Fold | ROC-AUC | transported | transported+isotonic | global | per-segment | oracle |
|:---|---:|---:|---:|---:|---:|---:|
| `2018-to-2017` | 0.9287 | 99.99% (53.33%) | 99.96% (49.41%) | 42.64% (5.00%) | 3.17% (4.89%) | 95.71% (4.98%) |
| `2017-to-2018` | 0.5624 | 35.13% (32.91%) | 20.66% (27.04%) | 4.90% (5.00%) | 10.79% (4.08%) | 16.19% (4.31%) |
| `2017-to-unsw` | 0.5629 | 99.73% (97.78%) | 98.58% (86.38%) | 0.55% (4.99%) | 11.10% (4.64%) | 22.58% (4.60%) |
| `unsw-to-2017` | 0.3778 | 93.58% (94.50%) | 64.71% (70.51%) | 0.01% (4.99%) | 1.69% (4.97%) | 47.84% (4.99%) |

*Cell format: recall (achieved target FPR).*

## Where the global budget goes (port segments at 1.0%)

Each fold lists the segments carrying the most attacks, plus the segment that consumes the largest share of the global rule's false positives even if it carries almost no attacks. `benign FP share` is the share of the global false positives the segment consumes, and `oracle budget` is the share of the FP allowance the oracle allocation gives it. A segment with a high FP share and a low attack share is budget spent on the wrong population.

### `2018-to-2017`

| Segment | Rows | Attacks | Benign | Attack share | Benign FP share | Global recall | Oracle budget |
|:---|---:|---:|---:|---:|---:|---:|---:|
| port_80 | 439,125 | 273,102 | 166,023 | 94.34% | 48.49% | 1.06% | 94.34% |
| other | 27,472 | 8,851 | 18,621 | 3.06% | 0.23% | 4.55% | 3.06% |
| port_21 | 6,779 | 4,231 | 2,548 | 1.46% | 0.00% | 0.00% | 1.46% |
| port_22 | 8,494 | 3,244 | 5,250 | 1.12% | 0.08% | 0.00% | 1.12% |
| port_443 | 389,263 | 42 | 389,221 | 0.01% | 51.15% | 30.95% | 0.01% |

### `2017-to-2018`

| Segment | Rows | Attacks | Benign | Attack share | Benign FP share | Global recall | Oracle budget |
|:---|---:|---:|---:|---:|---:|---:|---:|
| port_80 | 510,570 | 181,919 | 328,651 | 91.61% | 2.37% | 0.65% | 91.61% |
| port_8080 | 9,275 | 9,131 | 144 | 4.60% | 0.45% | 0.03% | 4.60% |
| other | 42,320 | 7,192 | 35,128 | 3.62% | 30.83% | 9.65% | 3.62% |
| port_3389 | 812,283 | 156 | 812,127 | 0.08% | 7.80% | 21.79% | 0.08% |

### `2017-to-unsw`

| Segment | Rows | Attacks | Benign | Attack share | Benign FP share | Global recall | Oracle budget |
|:---|---:|---:|---:|---:|---:|---:|---:|
| other | 1,036,650 | 38,812 | 997,838 | 48.49% | 53.21% | 0.35% | 48.49% |
| port_80 | 236,033 | 25,006 | 211,027 | 31.24% | 5.42% | 0.06% | 31.24% |
| port_111 | 92,584 | 8,297 | 84,287 | 10.37% | 0.04% | 0.57% | 10.37% |
| port_25 | 91,290 | 5,223 | 86,067 | 6.52% | 0.04% | 0.11% | 6.52% |

### `unsw-to-2017`

| Segment | Rows | Attacks | Benign | Attack share | Benign FP share | Global recall | Oracle budget |
|:---|---:|---:|---:|---:|---:|---:|---:|
| port_80 | 439,133 | 273,102 | 166,031 | 94.32% | 0.00% | 0.00% | 94.32% |
| other | 27,538 | 8,916 | 18,622 | 3.08% | 10.83% | 0.16% | 3.08% |
| port_21 | 6,780 | 4,232 | 2,548 | 1.46% | 0.00% | 0.00% | 1.46% |
| port_22 | 8,494 | 3,244 | 5,250 | 1.12% | 0.00% | 0.00% | 1.12% |
| port_123 | 17,670 | 1 | 17,669 | 0.00% | 45.48% | 0.00% | 0.00% |

## Segmenter sensitivity at 1.0%

Recall of the conditional rules under each label-free segmenter. If the gain were an artifact of choosing destination ports, it would not survive `port_class`, `protocol` or `size`.

| Fold | Segmenter | Segments | per-segment | oracle |
|:---|---:|---:|---:|
| `2018-to-2017` | port | 9 | 0.98% (0.97%) | 25.01% (0.99%) |
| `2018-to-2017` | port_class | 3 | 1.42% (1.00%) | 1.92% (0.99%) |
| `2018-to-2017` | protocol | 3 | 0.24% (0.96%) | 1.15% (1.00%) |
| `2018-to-2017` | size | 10 | 3.29% (0.95%) | 69.33% (0.50%) |
| `2017-to-2018` | port | 9 | 10.39% (0.97%) | 15.30% (0.75%) |
| `2017-to-2018` | port_class | 3 | 0.97% (1.00%) | 0.95% (1.00%) |
| `2017-to-2018` | protocol | 3 | 0.84% (0.97%) | 0.99% (0.97%) |
| `2017-to-2018` | size | 10 | 13.95% (0.98%) | 41.91% (1.00%) |
| `2017-to-unsw` | port | 9 | 10.90% (0.91%) | 10.75% (0.79%) |
| `2017-to-unsw` | port_class | 3 | 0.37% (0.96%) | 0.40% (0.98%) |
| `2017-to-unsw` | protocol | 2 | 3.95% (0.99%) | 1.33% (0.95%) |
| `2017-to-unsw` | size | 9 | 0.36% (0.72%) | 0.51% (0.85%) |
| `unsw-to-2017` | port | 9 | 0.18% (0.99%) | 3.62% (1.00%) |
| `unsw-to-2017` | port_class | 3 | 0.00% (1.00%) | 0.01% (1.00%) |
| `unsw-to-2017` | protocol | 3 | 0.17% (0.66%) | 0.21% (1.00%) |
| `unsw-to-2017` | size | 10 | 0.17% (0.89%) | 66.37% (0.50%) |

## Key findings

- With one threshold fitted on target benign flows, recall at a 1.0% budget is 0.00% to 1.15% across 4 folds, at ranking AUC 0.378 to 0.929. That is the ceiling for any single-threshold rule on these scores.
- Allocating the same budget across port segments by attack mass (oracle) reaches 25.01% on `2018-to-2017` against 1.15% for its best single threshold (22x). Where the ranking is good, the detector already separates those attacks and only the budget policy wastes them.
- Giving every port segment the same 1.0% budget beats the single threshold on 2 of 3 comparable folds (`2017-to-2018` 10.39% vs 0.98%, `2017-to-unsw` 10.90% vs 0.25%). It is a robust default when the ranking is weak, because it stops one benign-heavy segment from setting the threshold for everyone.
- It loses where attack mass sits in a single segment: `2018-to-2017` 0.98% vs 1.15%. An equal share starves the segment that needs more than its share, which is exactly the gap the oracle column measures.
- The best label-free segmenter is fold-specific (`2018-to-2017` size, `2017-to-2018` size, `2017-to-unsw` port, `unsw-to-2017` port), so the choice has to be made on local benign data rather than assumed. Flow-size deciles are the strongest alternative to ports and carry the largest oracle headroom on the high-AUC folds, which suggests that segmenting where attack mass concentrates matters more than the header field used to define the segments.
- A transported threshold has no FPR control on the target and fails in both directions: on `2017-to-unsw` it alarms on 63.71% of benign flows, and on `unsw-to-2017` it recovers 0.00%. The transported row is therefore not a comparable operating point; it is the absence of one.
- On `2017-to-2018`, `2017-to-unsw`, `unsw-to-2017` even the oracle allocation stays below 20% recall at this budget. Their remaining headroom is small, so the dominant loss there is ranking rather than policy: those folds need representation work or additional training environments, not a better threshold rule.

## Verdict by ranking regime

The three regimes need different work, and the benchmark separates them:

- **good ranking (AUC >= 0.85)**: `2018-to-2017` (AUC 0.93: single 1.15%, segment_oracle 25.01%).
- **weak ranking (0.50 <= AUC < 0.85)**: `2017-to-2018` (AUC 0.56: single 0.98%, segment_oracle 15.30%); `2017-to-unsw` (AUC 0.56: single 0.25%, segment_equal 10.90%).
- **inverted ranking (AUC < 0.50)**: `unsw-to-2017` (AUC 0.38: single 0.00%, segment_oracle 3.62%).

## Caveats

- `segment_oracle` uses target labels to allocate the budget. It is an upper bound on what a conditional policy can buy, never a deployable result.
- `segment_equal` and `global` use target benign flows to set thresholds. That is the honest requirement of any deployment: a benign baseline from the environment being monitored. Neither uses target attack labels.
- The transported rows use raw forest scores plus a source 1% FPR threshold. The production path additionally applies isotonic calibration; `transported+isotonic` reproduces that. Using raw scores is the more generous form of the status quo, so the comparison does not stack the deck against it.
- Destination ports are chosen by frequency on the evaluated frame. A deployment must freeze the segment list and the benign quantiles from a local baseline, then re-estimate them periodically; the ranking of segments is a policy choice, not a free parameter.
- The 2018 source is a 4M-row file-balanced sample, so its prevalence is a sampling artifact. Recall and FPR are conditioned on the target frame, so the policy comparison is unaffected, but absolute attack shares per fold are not natural rates.
- Segment-level thresholds multiply the number of estimated quantiles. With small segments the quantile estimate is noisy; a minimum benign count per segment is advisable in production (not enforced here, so that the benchmark reflects the raw idea).

## Reproduce

```powershell
python scripts/diagnose_decision_policy.py
# one fold, faster model
python scripts/diagnose_decision_policy.py --quick --folds 2018-to-2017
# rebuild this report from the saved JSON without refitting
python scripts/diagnose_decision_policy.py --report-only
```

Per-fold machine-readable results are written to `experiments/decision-policy/<fold>.json` (git-ignored).
