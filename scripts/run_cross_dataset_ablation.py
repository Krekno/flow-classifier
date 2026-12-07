"""Cross-dataset feature ablation: CSE-CIC-IDS2018 -> CIC-IDS2017.

The forest and logistic models are fitted on CSE-CIC-IDS2018, calibrated and
thresholded on a held-out 2018 split, and evaluated on all of CIC-IDS2017.
Feature sets are selected from 2018 training labels only; 2017 labels are
never used for selection, calibration or threshold choice.

Run from the repository root:

    python scripts/run_cross_dataset_ablation.py

Quick diagnostic:

    python scripts/run_cross_dataset_ablation.py --quick --target-rows 200000
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.flowclassifier.config import DEFAULT_CONFIG, load_config  # noqa: E402
from src.flowclassifier.cross_dataset import (  # noqa: E402
    DEFAULT_SENTINEL,
    feature_indices,
    group_metrics,
    load_deduplicated_source,
    predict_in_chunks,
    select_top_k_features,
    select_top_k_pruned_features,
    stratified_train_val_split,
    top_importances,
)
from src.flowclassifier.schema import FEATURE_COLUMNS, prepare_features  # noqa: E402
from src.flowclassifier.train import (  # noqa: E402
    _apply_calibration,
    _best_f1_threshold,
    _json_default,
    _metrics_at,
    _per_group,
    _threshold_for_fpr,
)

POSITIVE = "#b2182b"
NEGATIVE = "#2166ac"


def load_target(
    path: str | Path,
    dataset: str,
    *,
    threads: int = 8,
    max_rows: int | None = None,
    seed: int = 42,
    exclude_source_path: str | Path | None = None,
    exclude_source_dataset: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load target rows with the metadata needed for grouped evaluation.

    When ``exclude_source_path`` is given, target rows whose canonical
    flow-feature hash also appears in the source dataset are removed.  This
    prevents an exact cross-dataset duplicate from being both fitted and
    tested.
    """
    columns = FEATURE_COLUMNS + [
        "binary_label",
        "original_label",
        "source_file",
        "date",
        "split_day",
    ]
    select = ", ".join(f'"{column}"' for column in columns)
    hash_expr = "hash(" + ", ".join(f'"{column}"' for column in FEATURE_COLUMNS) + ")"
    con = duckdb.connect()
    try:
        con.execute(f"PRAGMA threads={int(threads)}")
        raw_rows = int(
            con.execute(
                "SELECT COUNT(*) FROM read_parquet(?) WHERE dataset = ?",
                [str(path), dataset],
            ).fetchone()[0]
        )
        if exclude_source_path:
            if not exclude_source_dataset:
                raise ValueError("exclude_source_dataset is required with exclude_source_path")
            params = [
                str(exclude_source_path),
                exclude_source_dataset,
                str(path),
                dataset,
            ]
            source_hashes = f"""
                WITH source_hashes AS (
                    SELECT DISTINCT {hash_expr} AS h
                    FROM read_parquet(?)
                    WHERE dataset = ?
                ),
                target AS (
                    SELECT *, {hash_expr} AS h
                    FROM read_parquet(?)
                    WHERE dataset = ?
                )
            """
            removed_attacks, removed_benign = con.execute(
                source_hashes
                + """
                SELECT
                    COALESCE(SUM(CASE WHEN t.binary_label = 1 THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN t.binary_label = 0 THEN 1 ELSE 0 END), 0)
                FROM target t
                JOIN source_hashes s ON t.h = s.h
                """,
                params,
            ).fetchone()
            frame = con.execute(
                source_hashes
                + f"""
                SELECT {select}
                FROM target t
                ANTI JOIN source_hashes s ON t.h = s.h
                """,
                params,
            ).fetchdf()
        else:
            removed_attacks = removed_benign = 0
            frame = con.execute(
                f"SELECT {select} FROM read_parquet(?) WHERE dataset = ?",
                [str(path), dataset],
            ).fetchdf()
    finally:
        con.close()
    if frame.empty:
        raise ValueError(f"No target rows for dataset {dataset!r} in {path}")
    frame = frame.reset_index(drop=True)
    if max_rows and len(frame) > max_rows:
        frame = frame.sample(n=max_rows, random_state=seed).reset_index(drop=True)
    report = {
        "raw_rows": raw_rows,
        "rows": int(len(frame)),
        "removed_rows": raw_rows - int(len(frame)),
        "removed_attacks": int(removed_attacks),
        "removed_benign": int(removed_benign),
        "overlap_excluded": bool(exclude_source_path),
    }
    return frame, report


def fit_and_evaluate(
    kind: str,
    features: list[str],
    *,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    target_meta: pd.DataFrame,
    target_dataset: str,
    seed: int,
    trees: int,
    chunk_rows: int,
    n_jobs: int,
    max_calibration: int = 200_000,
) -> dict[str, Any]:
    """Fit one model on one feature set and evaluate it on the target."""
    indices = feature_indices(features)
    X_fit = X_train[:, indices]
    X_holdout = X_val[:, indices]

    if kind == "logistic":
        scaler = StandardScaler().fit(X_fit)
        model = LogisticRegression(max_iter=500, class_weight="balanced")
        model.fit(scaler.transform(X_fit), y_train)
        p_val_raw = model.predict_proba(scaler.transform(X_holdout))[:, 1]

        def predict_fn(block: np.ndarray) -> np.ndarray:
            return model.predict_proba(scaler.transform(block))[:, 1]

        importance = np.abs(model.coef_[0])
    elif kind == "rf":
        model = RandomForestClassifier(
            n_estimators=trees,
            max_depth=25,
            min_samples_leaf=50,
            max_leaf_nodes=16384,
            max_features="sqrt",
            class_weight="balanced_subsample",
            bootstrap=True,
            n_jobs=n_jobs,
            random_state=seed,
        )
        model.fit(X_fit, y_train)
        p_val_raw = model.predict_proba(X_holdout)[:, 1]

        def predict_fn(block: np.ndarray) -> np.ndarray:
            return model.predict_proba(block)[:, 1]

        importance = model.feature_importances_
    else:
        raise ValueError(f"Unknown model kind: {kind}")

    del X_fit, X_holdout
    gc.collect()

    p_test_raw = predict_in_chunks(
        predict_fn,
        X_test,
        indices,
        chunk_rows=chunk_rows,
    )

    rng = np.random.default_rng(seed)
    if len(p_val_raw) > max_calibration:
        calibration_idx = rng.choice(
            len(p_val_raw), size=max_calibration, replace=False
        )
        cal_y = y_val[calibration_idx]
        cal_p = p_val_raw[calibration_idx]
    else:
        cal_y, cal_p = y_val, p_val_raw
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(cal_p, cal_y)

    p_val = _apply_calibration(p_val_raw, calibrator)
    p_test = _apply_calibration(p_test_raw, calibrator)

    f1_threshold = _best_f1_threshold(y_val, p_val)
    source_fpr_threshold = _threshold_for_fpr(y_val, p_val, 0.01)
    oracle_threshold = _threshold_for_fpr(y_test, p_test, 0.01)

    at_f1 = _metrics_at(y_test, p_test, f1_threshold)
    at_source_fpr = _metrics_at(y_test, p_test, source_fpr_threshold)
    at_oracle = _metrics_at(y_test, p_test, oracle_threshold)
    at_fixed = _metrics_at(y_test, p_test, 0.5)

    per_group = _per_group(
        target_meta,
        p_test,
        f1_threshold,
        f"{target_dataset}_from_source",
    )
    per_family = []
    for row in per_group["by_original_label"]:
        per_family.append(
            {
                "label": row["original_label"],
                "rows": row["rows"],
                "attacks": int(row.get("attack_rows", 0)),
                "recall": row.get("recall"),
                "fpr": row.get("fpr"),
                "predicted_positive_rate": row.get("predicted_positive_rate"),
                "mean_probability": row.get("mean_probability"),
            }
        )

    per_day = group_metrics(target_meta, p_test, f1_threshold, "date")

    friday_mask = target_meta["split_day"].astype(str).eq("test").to_numpy()
    friday: dict[str, Any] = {"rows": int(friday_mask.sum())}
    if friday_mask.any():
        friday.update(
            {
                "attacks": int(y_test[friday_mask].sum()),
                "at_source_f1": _metrics_at(
                    y_test[friday_mask], p_test[friday_mask], f1_threshold
                ),
                "at_source_fpr_1pct": _metrics_at(
                    y_test[friday_mask], p_test[friday_mask], source_fpr_threshold
                ),
            }
        )

    return {
        "feature_set": None,
        "model": kind,
        "n_features": len(features),
        "features": list(features),
        "top_importance": top_importances(features, importance),
        "thresholds": {
            "source_f1": float(f1_threshold),
            "source_fpr_1pct": float(source_fpr_threshold),
            "target_fpr_1pct_oracle": float(oracle_threshold),
        },
        "at_source_f1": at_f1,
        "at_source_fpr_1pct": at_source_fpr,
        "at_target_fpr_1pct": at_oracle,
        "at_fixed_0_5": at_fixed,
        "per_family": per_family,
        "per_day_at_source_f1": per_day,
        "friday": friday,
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _metric_rows(results: list[dict[str, Any]]) -> list[list[str]]:
    rows = []
    for item in results:
        metrics = item["at_source_f1"]
        rows.append(
            [
                item["feature_set"],
                item["model"],
                str(item["n_features"]),
                f"{item['thresholds']['source_f1']:.3f}",
                f"{metrics['roc_auc']:.4f}",
                f"{metrics['pr_auc']:.4f}",
                f"{metrics['f1']:.3f}",
                f"{metrics['precision']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['fpr']:.2%}",
                f"{metrics['brier']:.4f}",
                f"{item['at_target_fpr_1pct']['recall']:.3f}",
            ]
        )
    return rows


def write_report(
    results: list[dict[str, Any]],
    feature_sets: dict[str, list[str]],
    protocol: dict[str, Any],
    *,
    source_label: str,
    target_label: str,
    output: Path,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(
        results, key=lambda item: item["at_source_f1"]["roc_auc"], reverse=True
    )
    best_auc = ordered[0]
    best_f1 = max(results, key=lambda item: item["at_source_f1"]["f1"])
    full_rf = next(
        (
            item
            for item in results
            if item["feature_set"] == "full" and item["model"] == "rf"
        ),
        None,
    )
    non_full = [item for item in results if item["feature_set"] != "full"]
    best_non_full = (
        max(non_full, key=lambda item: item["at_source_f1"]["roc_auc"])
        if non_full
        else None
    )

    lines = [
        f"# Cross-dataset feature ablation: {source_label} → {target_label}",
        "",
        f"Train on {source_label}, calibrate and select the threshold on a held-out",
        f"2018 split, evaluate on {target_label}. Only source-selected correlated",
        "feature subsets are reported. They are ranked by absolute rank-biserial",
        "correlation with the label on the source training rows only. Target labels",
        "are used for evaluation only; the `target_fpr_1pct` figure is an oracle",
        "upper bound.",
        "",
        "## Protocol",
        "",
        _markdown_table(
            ["Item", "Value"],
            [
                ["Source dataset", protocol["source"]],
                ["Target dataset", protocol["target"]],
                ["Source raw rows", f"{protocol['source_raw_rows']:,}"],
                ["Source unique feature hashes", f"{protocol['source_unique_hashes']:,}"],
                ["Source duplicate rows", f"{protocol['source_duplicate_rows']:,}"],
                ["Conflicting duplicate groups", f"{protocol['conflicting_groups']:,}"],
                ["Source rows after dedup", f"{protocol['source_rows']:,}"],
                ["Source train rows", f"{protocol['train_rows']:,}"],
                ["Source validation rows", f"{protocol['val_rows']:,}"],
                ["RF training rows", f"{protocol['rf_train_rows']:,}"],
                ["Logistic training rows", f"{protocol['logistic_train_rows']:,}"],
                ["Feature-selection rows", f"{protocol['selection_rows']:,}"],
                ["Target raw rows", f"{protocol['target_raw_rows']:,}"],
                ["Target overlap removed", f"{protocol['target_overlap_rows']:,}"],
                ["Target overlap attacks", f"{protocol['target_overlap_attacks']:,}"],
                ["Target rows", f"{protocol['target_rows']:,}"],
                ["Target attacks", f"{protocol['target_attacks']:,}"],
                ["RF trees", str(protocol["rf_trees"])],
                ["Pruned-set width", str(protocol.get("prune_width", 0))],
                ["Seed", str(protocol["seed"])],
            ],
        ),
        "",
        "## Feature sets",
        "",
    ]
    feature_rows = []
    for name, features in feature_sets.items():
        if name == "full":
            description = "all 77 canonical features"
        else:
            description = ", ".join(f"`{feature}`" for feature in features)
        feature_rows.append([name, str(len(features)), description])
    lines += [
        _markdown_table(["Set", "Features", "Columns"], feature_rows),
        "",
        "## Results at the source-F1 threshold",
        "",
        _markdown_table(
            [
                "Feature set",
                "Model",
                "Features",
                "Threshold",
                "ROC-AUC",
                "PR-AUC",
                "F1",
                "Precision",
                "Recall",
                "FPR",
                "Brier",
                "Recall @ 1% target FPR",
            ],
            _metric_rows(ordered),
        ),
        "",
        "## At the source-1% FPR threshold",
        "",
    ]
    rows = []
    for item in ordered:
        metrics = item["at_source_fpr_1pct"]
        rows.append(
            [
                item["feature_set"],
                item["model"],
                f"{metrics['f1']:.3f}",
                f"{metrics['precision']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['fpr']:.2%}",
                f"{metrics['roc_auc']:.4f}",
            ]
        )
    lines += [
        _markdown_table(
            ["Feature set", "Model", "F1", "Precision", "Recall", "FPR", "ROC-AUC"],
            rows,
        ),
        "",
        "## At 1% target FPR (threshold fitted on the target; oracle)",
        "",
    ]
    rows = []
    for item in ordered:
        metrics = item["at_target_fpr_1pct"]
        rows.append(
            [
                item["feature_set"],
                item["model"],
                f"{metrics['threshold']:.3f}",
                f"{metrics['precision']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['f1']:.3f}",
                f"{metrics['fpr']:.2%}",
            ]
        )
    lines += [
        _markdown_table(
            ["Feature set", "Model", "Threshold", "Precision", "Recall", "F1", "FPR"],
            rows,
        ),
        "",
        f"## Per day on {target_label} at the source-F1 threshold",
        "",
        f"Best ranking model: `{best_auc['feature_set']} / {best_auc['model']}`.",
        "",
    ]
    rows = []
    for row in best_auc["per_day_at_source_f1"]:
        recall = "—" if row["attacks"] == 0 else f"{row['recall']:.3f}"
        rows.append(
            [
                str(row["group"])[:10],
                f"{row['rows']:,}",
                f"{row['attacks']:,}",
                recall,
                f"{row['fpr']:.2%}",
                f"{row['mean_probability']:.3f}",
            ]
        )
    lines += [
        _markdown_table(
            ["Date", "Rows", "Attacks", "Recall", "FPR", "Mean probability"],
            rows,
        ),
        "",
        f"## Per family on {target_label} at the source-F1 threshold",
        "",
        f"Best ranking model: `{best_auc['feature_set']} / {best_auc['model']}`.",
        "",
    ]
    rows = []
    for row in best_auc["per_family"][:20]:
        recall = "—" if row["attacks"] == 0 else f"{row['recall']:.3f}"
        mean_probability = (
            "—" if row["mean_probability"] is None else f"{row['mean_probability']:.3f}"
        )
        rows.append(
            [
                row["label"],
                f"{row['rows']:,}",
                f"{row['attacks']:,}",
                recall,
                mean_probability,
                f"{row['predicted_positive_rate']:.2%}",
            ]
        )
    lines += [
        _markdown_table(
            [
                "Family",
                "Rows",
                "Attacks",
                "Recall",
                "Mean probability",
                "Alarm rate",
            ],
            rows,
        ),
        "",
        "## Friday day-split subset at the source-F1 threshold",
        "",
    ]
    rows = []
    for item in ordered:
        friday = item["friday"]
        if not friday.get("rows") or "at_source_f1" not in friday:
            continue
        metrics = friday["at_source_f1"]
        rows.append(
            [
                item["feature_set"],
                item["model"],
                f"{friday['rows']:,}",
                f"{friday['attacks']:,}",
                f"{metrics['precision']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['f1']:.3f}",
                f"{metrics['fpr']:.2%}",
            ]
        )
    lines += [
        _markdown_table(
            [
                "Feature set",
                "Model",
                "Rows",
                "Attacks",
                "Precision",
                "Recall",
                "F1",
                "FPR",
            ],
            rows,
        ),
        "",
        "## Key findings",
        "",
    ]

    for label, item in (("Best ranking", best_auc), ("Best F1", best_f1)):
        metrics = item["at_source_f1"]
        lines.append(
            f"- **{label}: `{item['feature_set']} / {item['model']}`** — "
            f"ROC-AUC {metrics['roc_auc']:.4f}, PR-AUC {metrics['pr_auc']:.4f}, "
            f"F1 {metrics['f1']:.3f}, precision {metrics['precision']:.3f}, "
            f"recall {metrics['recall']:.3f}, FPR {metrics['fpr']:.2%}, "
            f"recall at 1% target FPR "
            f"{item['at_target_fpr_1pct']['recall']:.3f}."
        )
    if full_rf is not None:
        metrics = full_rf["at_source_f1"]
        lines.append(
            f"- **Full RF baseline** — ROC-AUC {metrics['roc_auc']:.4f}, "
            f"F1 {metrics['f1']:.3f}, recall {metrics['recall']:.3f}, "
            f"FPR {metrics['fpr']:.2%}."
        )
        if best_non_full is not None:
            delta = (
                best_non_full["at_source_f1"]["roc_auc"]
                - full_rf["at_source_f1"]["roc_auc"]
            )
            relation = "improves on" if delta >= 0 else "is worse than"
            lines.append(
                f"- **Best top-k set** — `{best_non_full['feature_set']} / "
                f"{best_non_full['model']}` {relation} the full RF by "
                f"{abs(delta):.4f} ROC-AUC on {target_label}."
            )
    reference = full_rf or best_auc
    oracle = reference["at_target_fpr_1pct"]
    reference_label = (
        "full RF"
        if full_rf is not None
        else f"{reference['feature_set']} / {reference['model']}"
    )
    lines.append(
        f"- **Operating point ({reference_label})** — the source-F1 threshold "
        f"gives {reference['at_source_f1']['recall']:.1%} recall at "
        f"{reference['at_source_f1']['fpr']:.2%} FPR. At the 1% target-FPR "
        f"budget the best achievable recall is {oracle['recall']:.1%} "
        f"(at {oracle['fpr']:.2%} FPR); that threshold must be estimated "
        "from local benign traffic rather than source labels."
    )
    pruned_name = f"top{protocol.get('prune_width', 0)}_pruned"
    pruned_results = [
        item for item in results if item["feature_set"] == pruned_name
    ]
    plain_name = f"top{protocol.get('prune_width', 0)}"
    plain_results = [item for item in results if item["feature_set"] == plain_name]
    if pruned_results and plain_results:
        pruned_best = max(
            pruned_results, key=lambda item: item["at_source_f1"]["roc_auc"]
        )
        plain_best = max(
            plain_results, key=lambda item: item["at_source_f1"]["roc_auc"]
        )
        lines.append(
            f"- **Collinearity check** — `{pruned_best['feature_set']} / "
            f"{pruned_best['model']}` reaches ROC-AUC "
            f"{pruned_best['at_source_f1']['roc_auc']:.4f}, versus "
            f"{plain_best['at_source_f1']['roc_auc']:.4f} for "
            f"`{plain_best['feature_set']} / {plain_best['model']}`."
        )
    weak = [
        row
        for row in best_auc["per_family"]
        if row["attacks"] >= 100 and row["recall"] is not None and row["recall"] < 0.5
    ]
    weak = sorted(weak, key=lambda row: row["attacks"], reverse=True)[:5]
    if weak:
        names = ", ".join(
            f"`{row['label']}` ({row['attacks']:,} attacks, recall {row['recall']:.2f})"
            for row in weak
        )
        lines.append(f"- **Weak families for the best model:** {names}.")
    lines += [
        "",
        "## Caveats",
        "",
        "- The 2018 sample is file-balanced (400k rows per source file), so its",
        "  attack prevalence is a sampling artifact; compare AUC and PR-AUC rather",
        "  than raw accuracy.",
        "- Source duplicates are removed before splitting. The source validation",
        "  split is stratified by binary label, not temporal, because the target",
        "  is 2017 and the 2018 sample is only used to fit and calibrate.",
        "- Target rows whose canonical flow-feature hash also appears in the source",
        "  before evaluation, so an exact cross-dataset duplicate is never both",
        "  fitted and tested. The removed counts are in the protocol table.",
        "- Feature selection uses source labels only. Sets are therefore deployable",
        "  for a 2018-trained model, but they are not optimised for 2017.",
        "- Top-k by univariate correlation can contain near-duplicate columns (for",
        "  example `packet_length_std` and `packet_length_variance`). The pruned",
        "  variant drops features with |Spearman| > 0.95 against an already selected",
        "  column.",
        "- The source-F1 and source-1% FPR operating points are not adapted to the",
        "  target. The 1% target-FPR row is an oracle diagnostic that separates",
        "  ranking quality from threshold shift.",
        "",
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_results(
    results: list[dict[str, Any]],
    output: Path,
    *,
    source_label: str,
    target_label: str,
) -> None:
    ordered = sorted(
        results, key=lambda item: item["at_source_f1"]["roc_auc"]
    )
    labels = [f"{item['feature_set']} / {item['model']}" for item in ordered]
    values = [item["at_source_f1"]["roc_auc"] for item in ordered]
    colors = [POSITIVE if item["model"] == "rf" else NEGATIVE for item in ordered]

    fig, ax = plt.subplots(figsize=(11, max(6, 0.38 * len(labels))))
    ax.barh(np.arange(len(labels)), values, color=colors, height=0.75)
    ax.set_yticks(np.arange(len(labels)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.axvline(0.5, color="black", linestyle="--", linewidth=1.0)
    ax.set_xlim(0.0, 1.0)
    ax.set_xlabel("Target ROC-AUC")
    ax.set_title(f"Cross-dataset ablation: {source_label} → {target_label}")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[figure] {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-data", default="data/processed/cic-ids-2018-4m.parquet"
    )
    parser.add_argument("--target-data", default="data/processed/dataset.parquet")
    parser.add_argument("--source", default="cic-ids-2018")
    parser.add_argument("--target", default="cic-ids-2017")
    parser.add_argument("--val-frac", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rf-trees", type=int, default=100)
    parser.add_argument("--rf-rows", type=int, default=1_000_000)
    parser.add_argument("--logistic-rows", type=int, default=300_000)
    parser.add_argument("--selection-rows", type=int, default=300_000)
    parser.add_argument(
        "--feature-widths", type=int, nargs="+", default=[5, 10, 15, 20]
    )
    parser.add_argument(
        "--include-full",
        action="store_true",
        help="Also fit the 77-feature baseline (off by default)",
    )
    parser.add_argument(
        "--prune-width",
        type=int,
        default=20,
        help="Add a top-K set that removes features with |Spearman| > 0.95; 0 disables",
    )
    parser.add_argument("--target-rows", type=int, default=None)
    parser.add_argument(
        "--keep-target-overlap",
        action="store_true",
        help="Do not remove target rows whose feature hash also appears in the source",
    )
    parser.add_argument("--chunk-rows", type=int, default=200_000)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument(
        "--quick",
        action="store_true",
        help="50 trees / 300k RF rows / 100k logistic and selection rows",
    )
    parser.add_argument(
        "--output",
        default="reports/cross-dataset-ablation/cross-dataset-ablation-2018-to-2017.md",
    )
    parser.add_argument(
        "--json", default="experiments/cross-dataset-ablation/2018_to_2017.json"
    )
    parser.add_argument(
        "--correlations",
        default="experiments/cross-dataset-ablation/feature_correlations_2018_train.csv",
    )
    parser.add_argument(
        "--figure",
        default="reports/cross-dataset-ablation/figures/auc_by_feature_set.png",
    )
    args = parser.parse_args()

    cfg = load_config(DEFAULT_CONFIG)
    sentinel = float(cfg["model"].get("sentinel", DEFAULT_SENTINEL))
    threads = int(cfg.get("duckdb", {}).get("threads", 8))

    if args.quick:
        args.rf_trees = min(args.rf_trees, 50)
        args.rf_rows = min(args.rf_rows, 300_000)
        args.logistic_rows = min(args.logistic_rows, 100_000)
        args.selection_rows = min(args.selection_rows, 100_000)

    start = time.time()
    print(f"[source] loading {args.source} from {args.source_data}")
    source_frame, dedup = load_deduplicated_source(
        args.source_data,
        dataset=args.source,
        feature_columns=FEATURE_COLUMNS,
        threads=threads,
    )
    print(
        f"[source] raw={dedup['raw_rows']:,} unique={dedup['unique_hashes']:,} "
        f"conflicting={dedup['conflicting_groups']:,} rows={dedup['rows']:,}"
    )
    train_frame, val_frame = stratified_train_val_split(
        source_frame,
        val_frac=args.val_frac,
        seed=args.seed,
    )
    del source_frame
    gc.collect()
    train_rows = len(train_frame)
    val_rows = len(val_frame)
    print(
        f"[source] train={train_rows:,} val={val_rows:,} "
        f"train attacks={int(train_frame['binary_label'].sum()):,}"
    )

    print(f"[features] ranking on {args.selection_rows:,} source train rows")
    _, correlation_stats = select_top_k_features(
        train_frame,
        k=max(args.feature_widths),
        max_rows=args.selection_rows,
        seed=args.seed,
        sentinel=sentinel,
    )
    feature_sets: dict[str, list[str]] = {}
    if args.include_full:
        feature_sets["full"] = list(FEATURE_COLUMNS)
    for width in sorted(args.feature_widths):
        feature_sets[f"top{width}"] = correlation_stats.head(width)[
            "feature"
        ].tolist()
    if args.prune_width and args.prune_width > 0:
        ranked_features = correlation_stats["feature"].tolist()
        feature_sets[f"top{args.prune_width}_pruned"] = (
            select_top_k_pruned_features(
                train_frame,
                ranked_features,
                k=args.prune_width,
                seed=args.seed,
            )
        )

    correlations_path = Path(args.correlations)
    correlations_path.parent.mkdir(parents=True, exist_ok=True)
    correlation_stats.to_csv(correlations_path, index=False)
    print(f"[features] wrote {correlations_path}")
    for name, features in feature_sets.items():
        print(f"[features] {name}: {len(features)}")

    rf_train = train_frame.sample(
        n=min(len(train_frame), args.rf_rows), random_state=args.seed
    )
    logistic_train = rf_train.sample(
        n=min(len(rf_train), args.logistic_rows), random_state=args.seed
    )
    print(
        f"[data] rf_train={len(rf_train):,} logistic_train={len(logistic_train):,}"
    )

    print("[data] preparing matrices")
    X_rf = prepare_features(rf_train, sentinel=sentinel)
    y_rf = rf_train["binary_label"].to_numpy(dtype=np.int8)
    X_logistic = prepare_features(logistic_train, sentinel=sentinel)
    y_logistic = logistic_train["binary_label"].to_numpy(dtype=np.int8)
    X_val = prepare_features(val_frame, sentinel=sentinel)
    y_val = val_frame["binary_label"].to_numpy(dtype=np.int8)
    del rf_train, logistic_train, train_frame, val_frame
    gc.collect()

    print(f"[target] loading {args.target} from {args.target_data}")
    target_frame, target_report = load_target(
        args.target_data,
        args.target,
        threads=threads,
        max_rows=args.target_rows,
        seed=args.seed,
        exclude_source_path=(
            None if args.keep_target_overlap else args.source_data
        ),
        exclude_source_dataset=args.source,
    )
    print(
        f"[target] rows={len(target_frame):,} "
        f"attacks={int(target_frame['binary_label'].sum()):,} "
        f"removed_overlap={target_report['removed_rows']:,} "
        f"(attacks={target_report['removed_attacks']:,})"
    )
    target_meta = target_frame[
        ["original_label", "binary_label", "date", "split_day"]
    ].copy()
    target_meta["dataset"] = args.target
    X_target = prepare_features(target_frame, sentinel=sentinel)
    y_target = target_frame["binary_label"].to_numpy(dtype=np.int8)
    del target_frame
    gc.collect()
    print("[data] matrices ready")

    results: list[dict[str, Any]] = []
    for name, features in feature_sets.items():
        indices = feature_indices(features)
        for kind in ("logistic", "rf"):
            print(
                f"[fit] {name} / {kind} ({len(features)} features)",
                flush=True,
            )
            X_train = X_logistic if kind == "logistic" else X_rf
            y_train = y_logistic if kind == "logistic" else y_rf
            fit_start = time.time()
            result = fit_and_evaluate(
                kind,
                features,
                X_train=X_train,
                y_train=y_train,
                X_val=X_val,
                y_val=y_val,
                X_test=X_target,
                y_test=y_target,
                target_meta=target_meta,
                target_dataset=args.target,
                seed=args.seed,
                trees=args.rf_trees,
                chunk_rows=args.chunk_rows,
                n_jobs=args.n_jobs,
            )
            result["feature_set"] = name
            results.append(result)
            metrics = result["at_source_f1"]
            print(
                f"  auc={metrics['roc_auc']:.4f} pr={metrics['pr_auc']:.4f} "
                f"f1={metrics['f1']:.3f} fpr={metrics['fpr']:.2%} "
                f"oracle_recall={result['at_target_fpr_1pct']['recall']:.3f} "
                f"({time.time() - fit_start:.0f}s)",
                flush=True,
            )

    protocol = {
        "source": args.source,
        "target": args.target,
        "source_raw_rows": dedup["raw_rows"],
        "source_unique_hashes": dedup["unique_hashes"],
        "source_duplicate_rows": dedup["duplicate_rows"],
        "conflicting_groups": dedup["conflicting_groups"],
        "source_rows": dedup["rows"],
        "train_rows": int(train_rows),
        "val_rows": int(val_rows),
        "rf_train_rows": int(len(X_rf)),
        "logistic_train_rows": int(len(X_logistic)),
        "selection_rows": int(min(args.selection_rows, train_rows)),
        "target_rows": int(len(X_target)),
        "target_attacks": int(y_target.sum()),
        "target_raw_rows": target_report["raw_rows"],
        "target_overlap_rows": target_report["removed_rows"],
        "target_overlap_attacks": target_report["removed_attacks"],
        "target_overlap_benign": target_report["removed_benign"],
        "target_overlap_excluded": target_report["overlap_excluded"],
        "rf_trees": int(args.rf_trees),
        "include_full": bool(args.include_full),
        "val_frac": float(args.val_frac),
        "prune_width": int(args.prune_width),
        "seed": int(args.seed),
    }
    source_correlations = (
        correlation_stats.astype(object)
        .where(pd.notnull(correlation_stats), None)
        .to_dict(orient="records")
    )
    payload = {
        "protocol": protocol,
        "feature_sets": feature_sets,
        "source_correlations": source_correlations,
        "results": results,
    }
    json_path = Path(args.json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(payload, indent=2, default=_json_default) + "\n",
        encoding="utf-8",
    )
    print(f"[json] {json_path}")

    source_label = {"cic-ids-2018": "CSE-CIC-IDS2018"}.get(
        args.source, args.source
    )
    target_label = {"cic-ids-2017": "CIC-IDS2017"}.get(
        args.target, args.target
    )
    write_report(
        results,
        feature_sets,
        protocol,
        source_label=source_label,
        target_label=target_label,
        output=Path(args.output),
    )
    print(f"[report] {args.output}")

    plot_results(
        results,
        Path(args.figure),
        source_label=source_label,
        target_label=target_label,
    )
    print(f"[done] {time.time() - start:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
