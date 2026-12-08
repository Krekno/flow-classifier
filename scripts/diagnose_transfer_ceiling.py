"""Diagnostic: how much of the 2018 -> 2017 gap is decision-rule resolution?

The main ablation reports "recall @ 1% target FPR" figures that are far below
the requested budget (for example 1.6% recall at 0.09% achieved FPR for
``top20_pruned / rf``).  That pattern is consistent with a coarse decision
rule: isotonic calibration maps many raw forest probabilities onto the same
calibrated value, so there is no threshold with an empirical FPR near 1%.

This script refits the single best configuration from the ablation report and
compares the operating point obtained three ways:

1. raw forest score, threshold cut row-wise (optimistic tie handling),
2. raw forest score, threshold cut at a value (ties included, deployable),
3. isotonic-calibrated score, same as (2).

It also reports per-family recall at the 1% budget so the flood families can
be compared on ranking quality alone.

    python scripts/diagnose_transfer_ceiling.py --quick
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from src.flowclassifier.cross_dataset import (  # noqa: E402
    DEFAULT_SENTINEL,
    load_deduplicated_source,
    predict_in_chunks,
    stratified_train_val_split,
)
from src.flowclassifier.schema import FEATURE_COLUMNS, prepare_features  # noqa: E402
from src.flowclassifier.train import _apply_calibration  # noqa: E402
from run_cross_dataset_ablation import load_target  # noqa: E402

# Exactly the top20_pruned set from the ablation report.
FEATURES = [
    "fwd_init_win_bytes",
    "fin_flag_count",
    "fwd_seg_size_min",
    "flow_bytes_per_s",
    "flow_iat_mean",
    "fwd_iat_min",
    "bwd_packet_length_std",
    "syn_flag_count",
    "bwd_init_win_bytes",
    "flow_iat_min",
    "rst_flag_count",
    "packet_length_std",
    "subflow_bwd_bytes",
    "bwd_packet_length_min",
    "packet_length_min",
    "flow_iat_std",
    "fwd_iat_mean",
    "fwd_packet_length_std",
    "fwd_act_data_pkts",
    "idle_max",
]


def operating_point(y: np.ndarray, scores: np.ndarray, budget: float) -> dict[str, Any]:
    """Operating point at an FPR budget, under two tie policies."""
    order = np.argsort(-scores, kind="stable")
    ordered_y = y[order]
    ordered_s = scores[order]
    neg = int((y == 0).sum())
    pos = int((y == 1).sum())
    fpr = np.cumsum(ordered_y == 0) / max(neg, 1)
    tpr = np.cumsum(ordered_y == 1) / max(pos, 1)
    index = int(np.searchsorted(fpr, budget, side="right")) - 1
    index = max(index, 0)
    threshold = float(ordered_s[index])

    predicted = scores >= threshold
    recall_cut = float((predicted & (y == 1)).sum() / max(pos, 1))
    fpr_cut = float((predicted & (y == 0)).sum() / max(neg, 1))
    return {
        "budget": float(budget),
        "threshold": threshold,
        "recall_rowcut": float(tpr[index]),
        "fpr_rowcut": float(fpr[index]),
        "recall_thresholdcut": recall_cut,
        "fpr_thresholdcut": fpr_cut,
        "precision_thresholdcut": float(
            (predicted & (y == 1)).sum() / max(int(predicted.sum()), 1)
        ),
    }


def per_family_recall(
    labels: np.ndarray, y: np.ndarray, scores: np.ndarray, threshold: float
) -> list[dict[str, Any]]:
    predicted = scores >= threshold
    rows: list[dict[str, Any]] = []
    frame = {"label": labels, "y": y, "pred": predicted, "score": scores}
    import pandas as pd

    df = pd.DataFrame(frame)
    for label, group in df.groupby("label", observed=True):
        attacks = int(group["y"].sum())
        if attacks == 0:
            rows.append(
                {
                    "label": str(label),
                    "attacks": 0,
                    "alarm_rate": float(group["pred"].mean()),
                    "mean_score": float(group["score"].mean()),
                }
            )
        else:
            rows.append(
                {
                    "label": str(label),
                    "attacks": attacks,
                    "recall": float(group.loc[group["y"] == 1, "pred"].mean()),
                    "mean_score": float(group.loc[group["y"] == 1, "score"].mean()),
                }
            )
    rows.sort(key=lambda row: row["attacks"], reverse=True)
    return rows


def atom_report(scores: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    unique, counts = np.unique(scores, return_counts=True)
    benign = scores[y == 0]
    benign_unique, benign_counts = np.unique(benign, return_counts=True)
    top = int(np.argmax(benign_counts))
    return {
        "unique_values": int(len(unique)),
        "largest_benign_atom_value": float(benign_unique[top]),
        "largest_benign_atom_share": float(benign_counts[top] / len(benign)),
        "benign_mean": float(benign.mean()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data", default="data/processed/cic-ids-2018-4m.parquet")
    parser.add_argument("--target-data", default="data/processed/dataset.parquet")
    parser.add_argument("--source", default="cic-ids-2018")
    parser.add_argument("--target", default="cic-ids-2017")
    parser.add_argument("--trees", type=int, default=100)
    parser.add_argument("--rf-rows", type=int, default=1_000_000)
    parser.add_argument("--val-frac", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument(
        "--json",
        default="experiments/cross-dataset-ablation/transfer_ceiling_diagnostic.json",
    )
    args = parser.parse_args()
    if args.quick:
        args.trees = min(args.trees, 50)
        args.rf_rows = min(args.rf_rows, 300_000)

    sentinel = DEFAULT_SENTINEL
    start = time.time()

    print(f"[source] {args.source}")
    source_frame, dedup = load_deduplicated_source(
        args.source_data,
        dataset=args.source,
        feature_columns=FEATURE_COLUMNS,
        threads=8,
    )
    train_frame, val_frame = stratified_train_val_split(
        source_frame, val_frac=args.val_frac, seed=args.seed
    )
    del source_frame
    gc.collect()
    print(f"[source] train={len(train_frame):,} val={len(val_frame):,}")

    rf_train = train_frame.sample(
        n=min(len(train_frame), args.rf_rows), random_state=args.seed
    )
    X_fit = prepare_features(rf_train, sentinel=sentinel, feature_columns=FEATURES)
    y_fit = rf_train["binary_label"].to_numpy(dtype=np.int8)
    X_val = prepare_features(val_frame, sentinel=sentinel, feature_columns=FEATURES)
    y_val = val_frame["binary_label"].to_numpy(dtype=np.int8)
    del rf_train, train_frame, val_frame
    gc.collect()

    print(f"[target] {args.target}")
    target_frame, target_report = load_target(
        args.target_data,
        args.target,
        threads=8,
        exclude_source_path=args.source_data,
        exclude_source_dataset=args.source,
    )
    labels = target_frame["original_label"].astype(str).to_numpy()
    X_target = prepare_features(
        target_frame, sentinel=sentinel, feature_columns=FEATURES
    )
    y_target = target_frame["binary_label"].to_numpy(dtype=np.int8)
    del target_frame
    gc.collect()
    print(
        f"[target] rows={len(X_target):,} attacks={int(y_target.sum()):,} "
        f"({time.time() - start:.0f}s)"
    )

    model = RandomForestClassifier(
        n_estimators=args.trees,
        max_depth=25,
        min_samples_leaf=50,
        max_leaf_nodes=16384,
        max_features="sqrt",
        class_weight="balanced_subsample",
        bootstrap=True,
        n_jobs=1,
        random_state=args.seed,
    )
    # joblib's threading backend also builds a multiprocessing pool, which some
    # sandboxes block, so this script stays single-threaded (n_jobs=1).
    model.fit(X_fit, y_fit)
    del X_fit
    gc.collect()

    columns = np.arange(len(FEATURES))
    p_val_raw = predict_in_chunks(
        lambda block: model.predict_proba(block)[:, 1], X_val, columns
    )
    p_target_raw = predict_in_chunks(
        lambda block: model.predict_proba(block)[:, 1], X_target, columns
    )
    del X_val, X_target
    gc.collect()
    print(f"[fit] done ({time.time() - start:.0f}s)")

    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(p_val_raw, y_val)
    p_target_cal = _apply_calibration(p_target_raw, calibrator)

    from sklearn.metrics import average_precision_score, roc_auc_score

    budgets = [0.001, 0.005, 0.01, 0.02, 0.05]
    comparison = []
    for budget in budgets:
        raw = operating_point(y_target, p_target_raw, budget)
        cal = operating_point(y_target, p_target_cal, budget)
        comparison.append(
            {
                "budget": budget,
                "raw": raw,
                "calibrated": cal,
            }
        )

    # Deployable variant: threshold set from local benign traffic quantile.
    benign_scores = np.sort(p_target_raw[y_target == 0])
    local = []
    for budget in (0.001, 0.01):
        threshold = float(np.quantile(benign_scores, 1.0 - budget))
        predicted = p_target_raw >= threshold
        local.append(
            {
                "budget": budget,
                "threshold": threshold,
                "recall": float((predicted & (y_target == 1)).sum() / y_target.sum()),
                "fpr": float((predicted & (y_target == 0)).sum() / (y_target == 0).sum()),
            }
        )

    at_1pct_raw = next(row for row in comparison if row["budget"] == 0.01)
    families = per_family_recall(
        labels, y_target, p_target_raw, at_1pct_raw["raw"]["threshold"]
    )

    payload = {
        "config": {
            "features": FEATURES,
            "trees": args.trees,
            "rf_rows": int(len(y_fit)),
            "seed": args.seed,
            "target_rows": int(len(y_target)),
            "target_attacks": int(y_target.sum()),
            "target_overlap_removed": target_report["removed_rows"],
            "source_duplicate_rows": dedup["duplicate_rows"],
        },
        "target_ranking": {
            "roc_auc_raw": float(roc_auc_score(y_target, p_target_raw)),
            "pr_auc_raw": float(average_precision_score(y_target, p_target_raw)),
            "roc_auc_calibrated": float(roc_auc_score(y_target, p_target_cal)),
        },
        "score_resolution": {
            "raw_raw": atom_report(p_target_raw, y_target),
            "raw_calibrated": atom_report(p_target_cal, y_target),
        },
        "operating_points": comparison,
        "local_benign_quantile": local,
        "per_family_at_1pct_raw": families,
        "fit_seconds": round(time.time() - start, 1),
    }
    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print("\n[ranking]", payload["target_ranking"])
    print("[resolution] raw:", payload["score_resolution"]["raw_raw"])
    print("[resolution] calibrated:", payload["score_resolution"]["raw_calibrated"])
    print("\nbudget | raw recall (rowcut / thresholdcut) | calibrated recall (rowcut / thresholdcut) | fpr")
    for row in comparison:
        raw, cal = row["raw"], row["calibrated"]
        print(
            f"{row['budget']:>6.3f} | {raw['recall_rowcut']:.4f} / {raw['recall_thresholdcut']:.4f}"
            f" | {cal['recall_rowcut']:.4f} / {cal['recall_thresholdcut']:.4f}"
            f" | raw fpr {raw['fpr_thresholdcut']:.4f} cal fpr {cal['fpr_thresholdcut']:.4f}"
        )
    print("\n[local benign quantile]", local)
    print("\n[per family at 1% raw]")
    for row in families[:12]:
        print("  ", row)
    print(f"\n[json] {out}")
    print(f"[done] {time.time() - start:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
