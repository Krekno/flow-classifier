"""Simple baselines used to contextualise the Random Forest results."""
from __future__ import annotations

import json
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .config import enabled_datasets, ensure_directories
from .schema import prepare_features
from .train import _json_default, _metrics_at, load_frame

DEFAULT_SEEDS = (0, 1, 2, 3, 4)
SUMMARY_METRICS = ("roc_auc", "pr_auc", "precision", "recall", "f1", "fpr")


def logistic_lodo(
    cfg: dict[str, Any],
    *,
    max_source_rows: int = 150_000,
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
    split: str = "day",
) -> dict[str, Any]:
    """Leave-one-dataset-out logistic regression baseline.

    A single source sample can give a misleading AUC because the linear
    boundary is unstable under domain shift, so the baseline is repeated across
    several source samples and reported as mean ± standard deviation.
    """
    split_col = "split_day" if split == "day" else "split_time"
    df = load_frame(cfg)
    names = list(enabled_datasets(cfg))
    results: dict[str, Any] = {}

    for target in names:
        source_pool = df[(df["dataset"] != target) & (df[split_col].isin(["train", "test"]))]
        target_df = df[(df["dataset"] == target) & (df[split_col] == "test")]
        if source_pool.empty or target_df.empty:
            continue

        X_target = prepare_features(target_df.reset_index(drop=True), sentinel=-999.0)
        y_target = target_df["binary_label"].to_numpy()
        runs: list[dict[str, Any]] = []
        for seed in seeds:
            rng = np.random.default_rng(seed)
            source_df = source_pool
            if len(source_df) > max_source_rows:
                idx = rng.choice(len(source_df), size=max_source_rows, replace=False)
                source_df = source_df.iloc[idx]

            X_source = prepare_features(source_df, sentinel=-999.0)
            y_source = source_df["binary_label"].to_numpy()
            scaler = StandardScaler().fit(X_source)
            model = LogisticRegression(max_iter=500, class_weight="balanced")
            model.fit(scaler.transform(X_source), y_source)
            probabilities = model.predict_proba(scaler.transform(X_target))[:, 1]
            metrics = _metrics_at(y_target, probabilities, 0.5)
            runs.append({"seed": int(seed), "source_rows": int(len(source_df)), "metrics": metrics})
            print(
                f"[baseline] target={target} seed={seed} "
                f"AUC={metrics['roc_auc']:.4f} F1@0.5={metrics['f1']:.4f} "
                f"FPR@0.5={metrics['fpr']:.4f}"
            )

        summary = {}
        for metric in SUMMARY_METRICS:
            values = np.array([run["metrics"][metric] for run in runs], dtype=float)
            summary[metric] = {
                "mean": float(values.mean()),
                "std": float(values.std()),
                "min": float(values.min()),
                "max": float(values.max()),
            }
        results[target] = {
            "target_rows": int(len(target_df)),
            "source_rows_per_seed": int(min(len(source_pool), max_source_rows)),
            "seeds": runs,
            "summary": summary,
        }
        print(
            f"[baseline] target={target} AUC={summary['roc_auc']['mean']:.4f} "
            f"± {summary['roc_auc']['std']:.4f} over {len(runs)} seeds"
        )

    directories = ensure_directories(cfg)
    out = directories["processed"] / "baseline_logistic_lodo.json"
    out.write_text(json.dumps(results, indent=2, default=_json_default) + "\n", encoding="utf-8")
    print(f"[baseline] wrote {out}")
    return results
