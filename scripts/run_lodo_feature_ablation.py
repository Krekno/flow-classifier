"""First LODO feature-subset ablation: CIC-IDS2017 -> CIC-UNSW-NB15.

This is the cheap diagnostic from the planning discussion.  It trains on the
2017 day-split train+test rows, calibrates and thresholds on the 2017
validation day, and evaluates on the UNSW 18 Feb test day.

Feature sets:

- full: all 77 features
- stable5 / stable9: sign-stable across all three datasets (oracle selection)
- drop_reversed: all features except those that flip sign 2017 <-> UNSW
- source_stable5/10/15/20: selected using 2017 data only (deployable rule)

Models: logistic regression and a 100-tree Random Forest.

Run from the repository root:

    python scripts/run_lodo_feature_ablation.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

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
from src.flowclassifier.feature_label import feature_label_stats  # noqa: E402
from src.flowclassifier.schema import FEATURE_COLUMNS, prepare_features  # noqa: E402
from src.flowclassifier.train import (  # noqa: E402
    _apply_calibration,
    _best_f1_threshold,
    _metrics_at,
    _per_group,
    _threshold_for_fpr,
    load_frame,
)

POSITIVE = "#b2182b"
NEGATIVE = "#2166ac"


def subset_xy(
    frame: pd.DataFrame,
    features: list[str],
    sentinel: float,
) -> tuple[np.ndarray, np.ndarray]:
    return (
        prepare_features(frame, feature_columns=features, sentinel=sentinel),
        frame["binary_label"].to_numpy(dtype=np.int8),
    )


def stable_feature_sets() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return oracle stable sets and the drop-reversed set from the report CSV."""
    path = ROOT / "reports" / "feature-label-correlation.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}; run the correlation script first")
    frame = pd.read_csv(path)
    columns = ["rank_biserial_2017", "rank_biserial_unsw", "rank_biserial_2018"]

    def pick(threshold: float, limit: int) -> list[str]:
        mask = (frame[columns] > threshold).all(axis=1) | (
            frame[columns] < -threshold
        ).all(axis=1)
        table = frame[mask].copy()
        table["score"] = table[columns].abs().mean(axis=1)
        table = table.sort_values("score", ascending=False).head(limit)
        return table["feature"].tolist()

    oracle = {
        "stable5": pick(0.10, 5),
        "stable9": pick(0.05, 9),
    }
    drop_reversed = {
        "drop_reversed": frame.loc[
            ~frame["sign_flip_2017_unsw"].fillna(False), "feature"
        ].tolist()
    }
    return oracle, drop_reversed


def source_stable_sets(
    source_train: pd.DataFrame,
    source_val: pd.DataFrame,
    *,
    seed: int,
    max_train_rows: int = 300_000,
) -> dict[str, list[str]]:
    """Select features using source labels only (no target information)."""
    train_sample = source_train.sample(
        n=min(len(source_train), max_train_rows), random_state=seed
    )
    val_sample = source_val.sample(
        n=min(len(source_val), max_train_rows), random_state=seed
    )
    train_stats = feature_label_stats(train_sample).set_index("feature")
    val_stats = feature_label_stats(val_sample).set_index("feature")
    merged = pd.DataFrame(
        {
            "train": train_stats["rank_biserial"],
            "val": val_stats["rank_biserial"],
        }
    ).dropna()
    same_sign = (merged["train"] * merged["val"] > 0) & (
        merged["train"].abs() >= 0.05
    ) & (merged["val"].abs() >= 0.05)
    merged = merged[same_sign].copy()
    merged["score"] = merged[["train", "val"]].abs().min(axis=1)
    merged = merged.sort_values("score", ascending=False)

    sets: dict[str, list[str]] = {}
    for size in (5, 10, 15, 20):
        features = merged.head(size).index.tolist()
        if len(features) == size:
            sets[f"source_stable{size}"] = features
    return sets


def fit_predict(
    kind: str,
    features: list[str],
    source_train: pd.DataFrame,
    source_val: pd.DataFrame,
    target: pd.DataFrame,
    *,
    seed: int,
    trees: int,
    sentinel: float,
    max_val_calibration: int = 200_000,
) -> dict:
    source_train = source_train.reset_index(drop=True)
    source_val = source_val.reset_index(drop=True)
    target = target.reset_index(drop=True)
    X_train, y_train = subset_xy(source_train, features, sentinel)
    X_val, y_val = subset_xy(source_val, features, sentinel)
    X_test, y_test = subset_xy(target, features, sentinel)

    if kind == "logistic":
        scaler = StandardScaler().fit(X_train)
        model = LogisticRegression(max_iter=500, class_weight="balanced")
        model.fit(scaler.transform(X_train), y_train)
        p_val_raw = model.predict_proba(scaler.transform(X_val))[:, 1]
        p_test_raw = model.predict_proba(scaler.transform(X_test))[:, 1]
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
            n_jobs=16,
            random_state=seed,
        )
        model.fit(X_train, y_train)
        p_val_raw = model.predict_proba(X_val)[:, 1]
        p_test_raw = model.predict_proba(X_test)[:, 1]
        importance = model.feature_importances_
    else:
        raise ValueError(kind)

    rng = np.random.default_rng(seed)
    if len(p_val_raw) > max_val_calibration:
        index = rng.choice(len(p_val_raw), size=max_val_calibration, replace=False)
        cal_y, cal_p = y_val[index], p_val_raw[index]
    else:
        cal_y, cal_p = y_val, p_val_raw
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(cal_p, cal_y)

    p_val = _apply_calibration(p_val_raw, calibrator)
    p_test = _apply_calibration(p_test_raw, calibrator)

    f1_threshold = _best_f1_threshold(y_val, p_val)
    fpr1_threshold = _threshold_for_fpr(y_val, p_val, 0.01)
    oracle_threshold = _threshold_for_fpr(y_test, p_test, 0.01)

    at_f1 = _metrics_at(y_test, p_test, f1_threshold)
    at_fpr1 = _metrics_at(y_test, p_test, fpr1_threshold)
    at_oracle = _metrics_at(y_test, p_test, oracle_threshold)
    per_group = _per_group(target, p_test, f1_threshold, "lodo_2017_to_unsw")
    families = [
        {
            "label": str(row["original_label"]),
            "rows": int(row["attack_rows"]),
            "recall": float(row["recall"]),
            "mean_probability": float(row["mean_probability"]),
        }
        for row in per_group["by_original_label"]
        if int(row.get("attack_rows", 0)) > 0
    ]

    top_importance = sorted(
        (
            {"feature": feature, "importance": float(value)}
            for feature, value in zip(features, importance)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )[:10]

    return {
        "model": kind,
        "n_features": len(features),
        "features": features,
        "top_importance": top_importance,
        "thresholds": {
            "source_f1": float(f1_threshold),
            "source_fpr_1pct": float(fpr1_threshold),
            "target_fpr_1pct_oracle": float(oracle_threshold),
        },
        "at_source_f1": at_f1,
        "at_source_fpr_1pct": at_fpr1,
        "at_target_fpr_1pct": at_oracle,
        "per_family": families,
    }


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def write_report(results: list[dict], output: Path, *, protocol: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(results, key=lambda item: item["at_source_f1"]["roc_auc"], reverse=True)
    lines = [
        "# LODO feature-subset ablation: CIC-IDS2017 → CIC-UNSW-NB15",
        "",
        "Train on the 2017 day-split train+test rows, calibrate and select the",
        "threshold on the 2017 validation day, evaluate on UNSW 18 Feb. The target",
        "labels are never used for fitting, calibration or threshold selection; the",
        "`target_fpr_1pct` column is an oracle upper bound.",
        "",
        "## Protocol",
        "",
        markdown_table(
            ["Item", "Value"],
            [
                ["Source train rows", f"{protocol['train_rows']:,}"],
                ["Source val rows", f"{protocol['val_rows']:,}"],
                ["Target test rows", f"{protocol['test_rows']:,}"],
                ["Target attacks", f"{protocol['test_attacks']:,}"],
                ["RF trees", str(protocol["rf_trees"])],
                ["RF rows", f"{protocol['rf_rows']:,}"],
                ["Logistic rows", f"{protocol['logistic_rows']:,}"],
                ["Seed", str(protocol["seed"])],
            ],
        ),
        "",
        "## Results at the source-F1 threshold",
        "",
    ]

    rows = []
    for item in ordered:
        metrics = item["at_source_f1"]
        rows.append(
            [
                item["feature_set"],
                item["model"],
                str(item["n_features"]),
                f"{metrics['roc_auc']:.4f}",
                f"{metrics['pr_auc']:.4f}",
                f"{metrics['f1']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['fpr']:.2%}",
                f"{item['at_target_fpr_1pct']['recall']:.3f}",
            ]
        )
    lines += [
        markdown_table(
            [
                "Feature set",
                "Model",
                "Features",
                "ROC-AUC",
                "PR-AUC",
                "F1",
                "Recall",
                "FPR",
                "Recall @ 1% target FPR",
            ],
            rows,
        ),
        "",
    ]

    best_auc = max(results, key=lambda item: item["at_source_f1"]["roc_auc"])
    best_f1 = max(results, key=lambda item: item["at_source_f1"]["f1"])
    full_rf = next(
        (
            item
            for item in results
            if item["feature_set"] == "full" and item["model"] == "rf"
        ),
        None,
    )
    lines += ["## Key findings", ""]
    for label, item in (("Best ranking", best_auc), ("Best F1", best_f1)):
        metrics = item["at_source_f1"]
        lines.append(
            f"- **{label}: `{item['feature_set']} / {item['model']}`** — "
            f"AUC {metrics['roc_auc']:.4f}, PR-AUC {metrics['pr_auc']:.4f}, "
            f"F1 {metrics['f1']:.3f}, recall {metrics['recall']:.3f}, "
            f"FPR {metrics['fpr']:.2%}, recall at 1% target FPR "
            f"{item['at_target_fpr_1pct']['recall']:.3f}."
        )
    if full_rf is not None:
        metrics = full_rf["at_source_f1"]
        lines.append(
            f"- **Full RF baseline** — AUC {metrics['roc_auc']:.4f}, "
            f"F1 {metrics['f1']:.3f}, FPR {metrics['fpr']:.2%}."
        )
    if best_f1["at_target_fpr_1pct"]["recall"] < 0.01:
        lines.append(
            "- **Caveat:** the best F1 set does not deliver recall at a 1% target "
            "FPR. Its ROC curve has a cliff between ~0.03% and ~3% FPR, so the "
            "gain is only usable if a ~3% FPR budget is acceptable."
        )
    lines.append("")

    lines += [
        "## Source-1% FPR threshold",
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
                f"{metrics['recall']:.3f}",
                f"{metrics['fpr']:.2%}",
            ]
        )
    lines += [
        markdown_table(["Feature set", "Model", "F1", "Recall", "FPR"], rows),
        "",
        "## Best sets by target AUC",
        "",
    ]

    for item in ordered[:5]:
        lines += [
            f"### {item['feature_set']} / {item['model']}",
            "",
            f"- Features ({item['n_features']}): "
            + ", ".join(f"`{feature}`" for feature in item["features"]),
            "",
            "| Family | Rows | Recall | Mean probability |",
            "|---|---:|---:|---:|",
        ]
        for family in item["per_family"]:
            lines.append(
                f"| {family['label']} | {family['rows']:,} | "
                f"{family['recall']:.3f} | {family['mean_probability']:.3f} |"
            )
        lines.append("")

    lines += [
        "## Reading notes",
        "",
        "- `stable5` and `stable9` use target labels to define the feature set;",
        "  they are an oracle ceiling, not a deployable rule.",
        "- `source_stable*` selects features using only 2017 labels, so it is the",
        "  fair zero-shot comparison.",
        "- AUC/PR-AUC measure ranking; F1/FPR at the source threshold measure",
        "  transfer of the operating point. The target-1% FPR column isolates",
        "  ranking from threshold shift.",
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_results(results: list[dict], output: Path) -> None:
    ordered = sorted(results, key=lambda item: item["at_source_f1"]["roc_auc"])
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
    ax.set_title("LODO 2017 → UNSW: feature-subset ablation")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[figure] {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="cic-ids-2017")
    parser.add_argument("--target", default="cic-unsw-nb15")
    parser.add_argument("--split", choices=["time", "day"], default="day")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rf-trees", type=int, default=100)
    parser.add_argument("--logistic-rows", type=int, default=300_000)
    parser.add_argument("--max-train-rows", type=int, default=None)
    parser.add_argument(
        "--output",
        default="reports/lodo-feature-ablation/lodo-feature-ablation-2017-to-unsw.md",
    )
    parser.add_argument(
        "--json", default="experiments/lodo-feature-ablation/2017_to_unsw.json"
    )
    parser.add_argument(
        "--figure",
        default="reports/lodo-feature-ablation/figures/auc_by_feature_set.png",
    )
    args = parser.parse_args()

    cfg = load_config(DEFAULT_CONFIG)
    sentinel = float(cfg["model"].get("sentinel", -999.0))
    split_col = "split_day" if args.split == "day" else "split_time"

    print(f"[load] {cfg['paths']['processed']}/dataset.parquet")
    frame = load_frame(cfg)
    source = frame[frame["dataset"] == args.source].copy()
    target = frame[
        (frame["dataset"] == args.target) & (frame[split_col] == "test")
    ].copy()
    source_train = source[source[split_col].isin(["train", "test"])].copy()
    source_val = source[source[split_col] == "val"].copy()
    del frame

    print(
        f"[data] train={len(source_train):,} val={len(source_val):,} "
        f"test={len(target):,} attacks={int(target['binary_label'].sum()):,}"
    )

    oracle, drop_reversed = stable_feature_sets()
    source_sets = source_stable_sets(
        source_train,
        source_val,
        seed=args.seed,
        max_train_rows=args.logistic_rows,
    )
    feature_sets: dict[str, list[str]] = {
        "full": list(FEATURE_COLUMNS),
        **oracle,
        **drop_reversed,
        **source_sets,
    }
    for name, features in feature_sets.items():
        print(f"[features] {name}: {len(features)}")

    logistic_train = source_train.sample(
        n=min(len(source_train), args.logistic_rows), random_state=args.seed
    )
    rf_train = source_train
    if args.max_train_rows and len(rf_train) > args.max_train_rows:
        rf_train = rf_train.sample(n=args.max_train_rows, random_state=args.seed)

    results: list[dict] = []
    for name, features in feature_sets.items():
        for kind in ("logistic", "rf"):
            print(f"[fit] {name} / {kind} ({len(features)} features)")
            train_frame = logistic_train if kind == "logistic" else rf_train
            result = fit_predict(
                kind,
                features,
                train_frame,
                source_val,
                target,
                seed=args.seed,
                trees=args.rf_trees,
                sentinel=sentinel,
            )
            result["feature_set"] = name
            results.append(result)
            metrics = result["at_source_f1"]
            print(
                f"  auc={metrics['roc_auc']:.4f} pr={metrics['pr_auc']:.4f} "
                f"f1={metrics['f1']:.3f} fpr={metrics['fpr']:.2%} "
                f"oracle_recall={result['at_target_fpr_1pct']['recall']:.3f}"
            )

    protocol = {
        "source": args.source,
        "target": args.target,
        "split": split_col,
        "train_rows": len(source_train),
        "val_rows": len(source_val),
        "test_rows": len(target),
        "test_attacks": int(target["binary_label"].sum()),
        "rf_trees": args.rf_trees,
        "rf_rows": len(rf_train),
        "logistic_rows": len(logistic_train),
        "seed": args.seed,
    }
    payload = {
        "protocol": protocol,
        "feature_sets": feature_sets,
        "results": results,
    }
    json_path = Path(args.json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(f"[json] {json_path}")

    write_report(results, Path(args.output), protocol=protocol)
    print(f"[report] {args.output}")

    plot_results(results, Path(args.figure))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
