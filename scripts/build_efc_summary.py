"""Build the consolidated EFC experiment summary.

Reads every ``experiments/efc/*/results.json`` produced by
``python -m src.flowclassifier.cli efc`` and writes:

    reports/efc/summary.md
    reports/efc/summary.json
    reports/efc/latest.md
    reports/efc/runs/<version>.md

Run from the repository root:

    python scripts/build_efc_summary.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS_GLOB = "experiments/efc/*/results.json"
REPORT_DIR = ROOT / "reports" / "efc"
RUN_REPORT_DIR = REPORT_DIR / "runs"


def _is_combined(run: dict) -> bool:
    return run["train"] in (None, "all") and run["eval"] in (None, "all")


def _names(value) -> str:
    if value in (None, "all"):
        return "all"
    if isinstance(value, (list, tuple)):
        return "+".join(str(item) for item in value)
    return str(value)


def _is_same_dataset(run: dict) -> bool:
    return not _is_combined(run) and _names(run["train"]) == _names(run["eval"])


def _is_date_window(run: dict) -> bool:
    return run.get("mode") == "date_window"


def _label(run: dict) -> str:
    if _is_combined(run):
        return "combined " + run["split"].replace("split_", "")
    if _is_date_window(run):
        train = "+".join(date[5:] for date in (run.get("train_dates") or []))
        test = "+".join(date[5:] for date in (run.get("test_dates") or [])) or "rest"
        suffix = " + train attacks" if run.get("include_train_date_attacks") else ""
        return f"dates {train} -> {test}{suffix}"
    if _is_same_dataset(run):
        return f"{_names(run['train'])} only " + run["split"].replace("split_", "")
    return f"LODO {_names(run['train'])} -> {_names(run['eval'])}"


def _load_runs() -> list[dict]:
    runs: list[dict] = []
    for path in sorted(ROOT.glob(RUNS_GLOB)):
        data = json.loads(path.read_text(encoding="utf-8"))
        protocol = data["protocol"]
        test = data["test"]["at_threshold"]
        runs.append(
            {
                "version": data["version"],
                "path": path.parent.relative_to(ROOT).as_posix(),
                "split": protocol["split"],
                "mode": protocol.get("mode", "split"),
                "calibration": protocol.get("calibration"),
                "train_dates": protocol.get("train_dates"),
                "test_dates": protocol.get("test_dates"),
                "include_train_date_attacks": protocol.get(
                    "include_train_date_attacks"
                ),
                "val_frac": protocol.get("val_frac"),
                "train": protocol.get("train_datasets"),
                "eval": protocol.get("eval_datasets"),
                "train_rows": protocol["train_rows"],
                "threshold": protocol["threshold"],
                "test_rows": test["rows"],
                "attacks": test["positives"],
                "auc": test["roc_auc"],
                "pr_auc": test["pr_auc"],
                "f1": test["f1"],
                "precision": test["precision"],
                "recall": test["recall"],
                "fpr": test["fpr"],
                "external": data.get("external"),
                "per_dataset": data["test"]["per_group"]["by_dataset"],
                "per_label": data["test"]["per_group"]["by_original_label"],
                "by_date": data["test"]["per_group"].get("by_date"),
                "rf": data.get("rf_baseline"),
            }
        )
    runs.sort(
        key=lambda run: (
            0 if _is_combined(run) and run["split"] == "split_time" else
            1 if _is_combined(run) else
            2 if _is_date_window(run) else
            3 if _is_same_dataset(run) else 4,
            _label(run),
        )
    )
    return runs


def _markdown(runs: list[dict]) -> str:
    lines = [
        "# Energy-based Flow Classifier (EFC) experiment",
        "",
        "This is an isolated experiment. It does not modify the Random Forest",
        "pipeline or its artifacts. Every run writes a self-contained directory",
        "under `experiments/efc/` (git-ignored) and a report under `reports/efc/`.",
        "",
        "## Setup",
        "",
        "- Model: single-class EFC trained on **benign flows only** (`efc` package,",
        "  inverse Potts model, Pontes et al. 2021).",
        "- Training sample: 100,000 benign flows, balanced across the source datasets.",
        "- Evaluation sample: capped at 200,000 rows per dataset (the RF reference",
        "  is scored on the same rows).",
        "- Discretisation: 20 quantile bins; categorical column: `protocol`.",
        "- Missing values: the Random Forest `-999` sentinel is replaced by the",
        "  training-benign median per column before fitting and scoring.",
        "- Threshold: 1% FPR on **source validation benign** energies. Attacks are",
        "  never used to fit the model or choose the threshold.",
        "- Score: empirical CDF of validation benign energies (monotone in energy,",
        "  bounded to `[0, 1]`). It is a rank score, not a calibrated probability,",
        "  so Brier scores and absolute values should not be read as probabilities.",
        "- External: 400,000-row reservoir sample of the 4M CSE-CIC-IDS2018 sample.",
        "",
        "## Results",
        "",
        "Combined runs train on benign flows from both datasets. Date-window runs",
        "fit on benign flows from the listed dates and test on other dates. LODO",
        "runs train on the source dataset only and apply the source threshold",
        "unchanged.",
        "",
        "| Run | Test rows | Attacks | ROC-AUC | PR-AUC | F1 | Precision | Recall | FPR |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for run in runs:
        lines.append(
            f"| {_label(run)} | {run['test_rows']:,} | {run['attacks']:,} | "
            f"{run['auc']:.4f} | {run['pr_auc']:.4f} | {run['f1']:.3f} | "
            f"{run['precision']:.3f} | {run['recall']:.3f} | {run['fpr']:.2%} |"
        )

    lines += [
        "",
        "## Comparison with the supervised RF",
        "",
        "Both models use the same test rows and their own validation-selected",
        "threshold. The RF reference is not retuned for this table.",
        "",
        "| Run | EFC ROC-AUC | EFC F1 | RF ROC-AUC | RF F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for run in runs:
        rf = run["rf"]
        if not rf:
            continue
        metrics = rf["metrics"]
        lines.append(
            f"| {_label(run)} | {run['auc']:.4f} | {run['f1']:.3f} | "
            f"{metrics['roc_auc']:.4f} | {metrics['f1']:.3f} |"
        )

    lines += [
        "",
        "## In-domain detail",
        "",
        "| Run | Dataset | Rows | Attacks | ROC-AUC | F1 | Recall | FPR |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for run in runs:
        for name, metrics in run["per_dataset"].items():
            if not metrics.get("roc_auc"):
                continue
            lines.append(
                f"| {_label(run)} | {name} | {metrics['rows']:,} | "
                f"{metrics['positives']:,} | {metrics['roc_auc']:.4f} | "
                f"{metrics['f1']:.3f} | {metrics['recall']:.3f} | "
                f"{metrics['fpr']:.2%} |"
            )

    date_runs = [run for run in runs if _is_date_window(run)]
    if date_runs:
        lines += [
            "",
            "## Date-window runs: per-day test results",
            "",
            "| Run | Date | Rows | Attacks | ROC-AUC | F1 | Recall | FPR |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for run in date_runs:
            for row in sorted(
                run.get("by_date") or [], key=lambda item: str(item["name"])
            ):
                auc = "n/a" if row.get("roc_auc") is None else f"{row['roc_auc']:.4f}"
                lines.append(
                    f"| {_label(run)} | {row['name']} | {row['rows']:,} | "
                    f"{row['positives']:,} | {auc} | {row['f1']:.3f} | "
                    f"{row['recall']:.3f} | {row['fpr']:.2%} |"
                )

    lines += [
        "",
        "## External CSE-CIC-IDS2018",
        "",
        "The source threshold is the 1% FPR point on the source validation benign",
        "flows. The last column re-thresholds on the target at 1% FPR as an oracle",
        "upper bound; labels are never used to fit the model.",
        "",
        "| Run | AUC | PR-AUC | F1 | Recall | FPR @ source threshold | Recall @ 1% target FPR |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for run in runs:
        external = run["external"]
        if not external:
            continue
        point = external["at_threshold"]
        oracle = external["at_oracle_fpr"]
        lines.append(
            f"| {_label(run)} | {point['roc_auc']:.4f} | {point['pr_auc']:.4f} | "
            f"{point['f1']:.3f} | {point['recall']:.3f} | {point['fpr']:.2%} | "
            f"{oracle['recall']:.3f} |"
        )

    chronological = next(
        run for run in runs if _is_combined(run) and run["split"] == "split_time"
    )
    families = [
        row for row in chronological["per_label"] if row.get("attack_rows", 0) > 0
    ]
    families.sort(key=lambda row: row["rows"], reverse=True)
    lines += [
        "",
        "## Chronological per-family recall",
        "",
        "| Label | Rows | Recall |",
        "|---|---:|---:|",
    ]
    for row in families:
        lines.append(
            f"| {row['original_label']} | {row['rows']:,} | {row['recall']:.3f} |"
        )

    external = chronological["external"]
    lines += [
        "",
        "## External 2018 by file (chronological model)",
        "",
        "| File | Rows | Attacks | ROC-AUC | Recall | FPR |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in sorted(external["per_file"], key=lambda item: item["name"]):
        auc = "n/a" if row.get("roc_auc") is None else f"{row['roc_auc']:.4f}"
        lines.append(
            f"| {row['name']} | {row['rows']:,} | {row['positives']:,} | {auc} | "
            f"{row['recall']:.3f} | {row['fpr']:.2%} |"
        )

    lines += [
        "",
        "## Run directories",
        "",
        "| Run | Artifact |",
        "|---|---|",
    ]
    for run in runs:
        lines.append(f"| {_label(run)} | `{run['path']}` |")

    lines += [
        "",
        "## Reading the results",
        "",
        "- In-domain temporal ranking is decent (ROC-AUC 0.89-0.91) but well below",
        "  the supervised Random Forest (0.997). At a fixed 1% FPR the EFC recall is",
        "  only about 31%, because most attack families sit close to the benign",
        "  density.",
        "- The cross-day combined model fares better (ROC-AUC 0.956), but its UNSW",
        "  recall is still low (0.123) and it alarms on 8.2% of external 2018 benign",
        "  flows. This is domain shift, not a thresholding problem.",
        "- LODO anti-generalises: both folds fall below ROC-AUC 0.5 and, at the",
        "  source threshold, flag 49-68% of target benign flows. A benign-density",
        "  model transfers even worse than the supervised Random Forest across",
        "  datasets.",
        "- On 2018 the EFC is near chance (AUC 0.47-0.63). DDoS-LOIC-HTTP is the",
        "  only family with meaningful recall (0.51); Hulk, HOIC, brute force and",
        "  infiltration are not. The 2017-only model transfers best (AUC 0.631),",
        "  which suggests that mixing two domains blurs the benign density.",
        "- Date-window runs fit on the listed benign days and test on later days",
        "  plus attacks from the fit days. Their per-day table shows that the",
        "  aggregate is dominated by whichever family is most frequent on the test",
        "  days (DDoS on Friday, DoS on Wednesday), so read it alongside the",
        "  per-family breakdown.",
        "- These results reproduce the published EFC weaknesses on Portscan,",
        "  reconnaissance and web attacks. They do **not** reproduce the published",
        "  0.86 AUROC because that protocol used a random split, while this one is",
        "  chronological, cross-day and cross-dataset.",
        "",
        "## Reproduce",
        "",
        "```powershell",
        'python -m pip install "cython>=3.0" setuptools wheel',
        'python -m pip install --no-build-isolation "git+https://github.com/EnergyBasedFlowClassifier/EFC-package.git"',
        "",
        "python -m src.flowclassifier.cli efc --split time --rf-model runs/20261205-230903_rf_time/model.joblib",
        "python -m src.flowclassifier.cli efc --split day --rf-model runs/20261205-233503_rf_day/model.joblib",
        "python -m src.flowclassifier.cli efc --split day --train-datasets cic-unsw-nb15 --eval-datasets cic-ids-2017",
        "python -m src.flowclassifier.cli efc --split day --train-datasets cic-ids-2017 --eval-datasets cic-unsw-nb15",
        "python -m src.flowclassifier.cli efc --train-dates 2017-07-03 2017-07-04 --test-dates 2017-07-05 2017-07-06 2017-07-07 --include-train-attacks --val-frac 0.15 --max-eval-rows 0 --train-datasets cic-ids-2017 --eval-datasets cic-ids-2017",
        "python scripts/build_efc_summary.py",
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    runs = _load_runs()
    if not runs:
        raise SystemExit("No EFC runs found under experiments/efc/")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    RUN_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "summary.md").write_text(_markdown(runs), encoding="utf-8")

    sys.path.insert(0, str(ROOT))
    from src.flowclassifier.efc_experiment import _markdown as run_markdown

    latest = ("", "")
    for path in sorted(ROOT.glob(RUNS_GLOB)):
        data = json.loads(path.read_text(encoding="utf-8"))
        markdown = run_markdown(data)
        (RUN_REPORT_DIR / f"{data['version']}.md").write_text(markdown, encoding="utf-8")
        (path.parent / "summary.md").write_text(markdown, encoding="utf-8")
        if data["version"] > latest[0]:
            latest = (data["version"], markdown)
    if latest[0]:
        (REPORT_DIR / "latest.md").write_text(latest[1], encoding="utf-8")

    payload = {
        "runs": [
            {
                key: value
                for key, value in run.items()
                if key not in (
                    "per_dataset",
                    "per_label",
                    "by_date",
                    "external",
                    "rf",
                )
            }
            for run in runs
        ],
        "external": {
            _label(run): run["external"] for run in runs if run["external"]
        },
    }
    (REPORT_DIR / "summary.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {REPORT_DIR / 'summary.md'} ({len(runs)} runs)")


if __name__ == "__main__":
    main()
