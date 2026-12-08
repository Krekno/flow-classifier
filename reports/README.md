# Reports

One directory per experiment. Each directory holds the Markdown report, the
machine-readable artifacts (CSV/JSON) it produced, and a `figures/`
subdirectory with its plots, so an experiment can be read, cited and removed as
a unit. Experiment IDs match the tables in
[`../docs/EXPERIMENTS.md`](../docs/EXPERIMENTS.md).

| Directory | Experiment | Contents |
|---|---|---|
| [`rf-summary/`](rf-summary/) | RF-1 to RF-6 combined Random Forest runs and domain-shift diagnostics | `summary.md` |
| [`external-2018/`](external-2018/) | RF-7 external CSE-CIC-IDS2018 check | `summary.md`, `results.json` |
| [`feature-label/`](feature-label/) | RF-8 feature-to-label correlation | `feature-label-correlation.md`, `.csv`, `figures/` |
| [`attack-type/`](attack-type/) | RF-9 attack-family correlation | `attack-type-correlation.md`, `.csv`, `attack-type-label-map.csv`, `figures/` |
| [`lodo-feature-ablation/`](lodo-feature-ablation/) | RF-10 leave-one-dataset-out feature ablation (2017 to UNSW) | `lodo-feature-ablation-2017-to-unsw.md`, `figures/` |
| [`cross-dataset-ablation/`](cross-dataset-ablation/) | RF-11 reverse-direction feature ablation (2018 to 2017) | `cross-dataset-ablation-2018-to-2017.md`, `figures/` |
| [`decision-policy/`](decision-policy/) | RF-12 decision-policy benchmark across the four transfer folds | `summary.md` |
| [`efc/`](efc/) | EFC-1 to EFC-4 benign-only Energy-based Flow Classifier | `summary.md`, `summary.json`, `latest.md`, `runs/` |
| [`sunum/`](sunum/) | Figures used by `docs/SUNUM_TR.md` | `figures/` |

## Regenerating

All reports are generated from saved artifacts, never edited by hand:

```powershell
# rf-summary: aggregate runs/*/metrics.json
python -m src.flowclassifier.cli report

# external-2018
python -m src.flowclassifier.cli eval-external --data data/processed/cic-ids-2018-4m.parquet --models runs/<run>/model.joblib

# feature-label and attack-type
python scripts/plot_feature_label_correlation.py
python scripts/plot_attack_type_correlation.py

# lodo-feature-ablation and cross-dataset-ablation
python scripts/run_lodo_feature_ablation.py
python scripts/run_cross_dataset_ablation.py

# decision-policy (report can be rebuilt without refitting)
python scripts/diagnose_decision_policy.py
python scripts/diagnose_decision_policy.py --report-only

# efc
python scripts/build_efc_summary.py
```

Raw run artifacts (`runs/`, `experiments/`) are git-ignored; the reports are
committed so results stay readable without re-running anything.
