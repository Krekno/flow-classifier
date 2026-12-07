"""Aggregate saved training runs into a Markdown summary table."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import ensure_directories


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def summarize_runs(cfg: dict[str, Any]) -> Path:
    directories = ensure_directories(cfg)
    runs_dir = directories["runs"]
    rows: list[dict[str, Any]] = []
    for run_dir in sorted(path for path in runs_dir.iterdir() if path.is_dir()):
        metrics_path = run_dir / "metrics.json"
        run_path = run_dir / "run.json"
        if not metrics_path.exists() or not run_path.exists():
            continue
        metrics = _load(metrics_path)
        run = _load(run_path)
        name = run_dir.name.split("_", 1)[-1]
        rows.append(
            {
                "run": name,
                "rows": int(metrics.get("rows", run.get("test_rows", 0))),
                "attacks": int(metrics.get("positives", 0)),
                "threshold": float(metrics.get("threshold", run.get("threshold", 0.0))),
                "precision": float(metrics.get("precision", 0.0)),
                "recall": float(metrics.get("recall", 0.0)),
                "f1": float(metrics.get("f1", 0.0)),
                "fpr": float(metrics.get("fpr", 0.0)),
                "roc_auc": metrics.get("roc_auc"),
                "pr_auc": metrics.get("pr_auc"),
            }
        )

    lines = [
        "# Run summary",
        "",
        "Generated from `runs/*/metrics.json`. The headline model is `rf_time`;",
        "`rf_day` is the cross-day stress test and `lodo_*` are leave-one-dataset-out.",
        "",
        "| Run | Test rows | Attacks | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        roc = "—" if row["roc_auc"] is None else f"{row['roc_auc']:.4f}"
        pr = "—" if row["pr_auc"] is None else f"{row['pr_auc']:.4f}"
        lines.append(
            f"| {row['run']} | {row['rows']:,} | {row['attacks']:,} | "
            f"{row['threshold']:.3f} | {row['precision']:.3f} | {row['recall']:.3f} | "
            f"{row['f1']:.3f} | {row['fpr']:.2%} | {roc} | {pr} |"
        )
    lines.append("")

    processed = Path(cfg["paths"]["processed"])
    adversarial_path = processed / "adversarial.json"
    baseline_path = processed / "baseline_logistic_lodo.json"
    if adversarial_path.exists() or baseline_path.exists():
        lines.extend(["## Domain-shift diagnostics", ""])
    if adversarial_path.exists():
        adversarial = _load(adversarial_path)
        lines.append(
            f"- Adversarial validation: dataset-origin ROC-AUC "
            f"{adversarial['roc_auc']:.4f}, accuracy {adversarial['accuracy']:.4f} "
            f"on {adversarial['rows']:,} flows."
        )
    if baseline_path.exists():
        baseline = _load(baseline_path)
        for target, result in baseline.items():
            auc = result["summary"]["roc_auc"]
            lines.append(
                f"- Logistic LODO for {target}: AUC {auc['mean']:.3f} +/- {auc['std']:.3f} "
                f"(range {auc['min']:.3f}-{auc['max']:.3f}) over "
                f"{len(result['seeds'])} source samples."
            )
    if adversarial_path.exists() or baseline_path.exists():
        lines.append("")

    out_dir = Path(cfg["_root"]) / "reports" / "rf-summary"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "summary.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[report] wrote {out} ({len(rows)} runs)")
    return out
