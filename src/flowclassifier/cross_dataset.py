"""Helpers for cross-dataset feature-subset experiments.

These utilities support experiments that fit on one capture and evaluate on a
different capture.  Exact feature duplicates are removed before splitting, and
feature subsets are selected with source labels only so the target labels stay
out of the selection loop.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import duckdb
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from .feature_label import feature_label_stats
from .schema import FEATURE_COLUMNS

DEFAULT_SENTINEL = -999.0


def _ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def load_deduplicated_source(
    path: str | Path,
    *,
    dataset: str | None = None,
    feature_columns: list[str] | None = None,
    threads: int = 8,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load a source parquet and drop exact feature duplicates.

    Duplicate groups whose members disagree on ``binary_label`` are removed
    entirely, matching the leakage policy used by the main pipeline.  The
    returned report records the raw row count, the number of unique feature
    hashes and the number of conflicting groups.
    """
    features = list(feature_columns or FEATURE_COLUMNS)
    hash_expr = "hash(" + ", ".join(_ident(column) for column in features) + ")"
    where = "WHERE dataset = ?" if dataset else ""
    params: list[Any] = [str(path)]
    if dataset:
        params.append(dataset)

    con = duckdb.connect()
    try:
        con.execute(f"PRAGMA threads={int(threads)}")
        stats = con.execute(
            f"""
            WITH hashed AS (
                SELECT {hash_expr} AS dedup_hash, binary_label
                FROM read_parquet(?) {where}
            ),
            conflicts AS (
                SELECT COUNT(*) AS conflicting_groups
                FROM (
                    SELECT dedup_hash
                    FROM hashed
                    GROUP BY dedup_hash
                    HAVING COUNT(DISTINCT binary_label) > 1
                )
            )
            SELECT
                (SELECT COUNT(*) FROM hashed) AS raw_rows,
                (SELECT COUNT(DISTINCT dedup_hash) FROM hashed) AS unique_hashes,
                conflicts.conflicting_groups
            FROM conflicts
            """,
            params,
        ).fetchone()
        raw_rows, unique_hashes, conflicting_groups = (int(value) for value in stats)
        frame = con.execute(
            f"""
            WITH hashed AS (
                SELECT *, {hash_expr} AS dedup_hash
                FROM read_parquet(?) {where}
            ),
            conflicting AS (
                SELECT dedup_hash
                FROM hashed
                GROUP BY dedup_hash
                HAVING COUNT(DISTINCT binary_label) > 1
            ),
            ranked AS (
                SELECT *,
                       row_number() OVER (
                           PARTITION BY dedup_hash
                           ORDER BY timestamp
                       ) AS rn
                FROM hashed
                WHERE dedup_hash NOT IN (SELECT dedup_hash FROM conflicting)
            )
            SELECT * EXCLUDE (rn, dedup_hash)
            FROM ranked
            WHERE rn = 1
            ORDER BY dedup_hash
            """,
            params,
        ).fetchdf()
    finally:
        con.close()

    report = {
        "raw_rows": raw_rows,
        "unique_hashes": unique_hashes,
        "duplicate_rows": raw_rows - unique_hashes,
        "conflicting_groups": conflicting_groups,
        "rows": int(len(frame)),
    }
    return frame, report


def stratified_train_val_split(
    frame: pd.DataFrame,
    *,
    label_column: str = "binary_label",
    val_frac: float = 0.2,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a source frame into train/validation, preserving class balance."""
    if not 0.0 < val_frac < 1.0:
        raise ValueError("val_frac must be between 0 and 1")
    labels = frame[label_column].to_numpy()
    if len(np.unique(labels)) < 2:
        raise ValueError("source frame must contain both classes")
    train_idx, val_idx = train_test_split(
        np.arange(len(frame)),
        test_size=val_frac,
        random_state=seed,
        stratify=labels,
    )
    return (
        frame.iloc[train_idx].reset_index(drop=True),
        frame.iloc[val_idx].reset_index(drop=True),
    )


def select_top_k_features(
    frame: pd.DataFrame,
    *,
    k: int,
    label_column: str = "binary_label",
    max_rows: int = 300_000,
    seed: int = 42,
    sentinel: float = DEFAULT_SENTINEL,
) -> tuple[list[str], pd.DataFrame]:
    """Rank features by absolute rank-biserial correlation and return top-k.

    ``frame`` must contain source rows only.  The statistics are computed on a
    reservoir sample of at most ``max_rows`` rows to keep runtime predictable.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    if len(frame) > max_rows:
        sample = frame.sample(n=max_rows, random_state=seed)
    else:
        sample = frame
    stats = feature_label_stats(
        sample,
        label_column=label_column,
        sentinel=sentinel,
    )
    stats = stats.copy()
    stats["abs_rank_biserial"] = stats["rank_biserial"].abs()
    stats = stats.sort_values(
        "abs_rank_biserial", ascending=False, na_position="last"
    ).reset_index(drop=True)
    selected = stats.head(k)["feature"].tolist()
    if len(selected) < k:
        raise ValueError(f"Only {len(selected)} features available, need {k}")
    return selected, stats


def select_top_k_pruned_features(
    frame: pd.DataFrame,
    ranked_features: list[str],
    *,
    k: int,
    max_abs_corr: float = 0.95,
    max_rows: int = 50_000,
    seed: int = 42,
) -> list[str]:
    """Greedily pick top-ranked features while removing near-duplicates.

    Features are visited in the supplied ranking order; a feature is skipped if
    its absolute Spearman correlation with an already selected feature exceeds
    ``max_abs_corr``.  This keeps the set interpretable when several flow
    statistics are simple transforms of one another.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    sample = (
        frame.sample(n=max_rows, random_state=seed)
        if len(frame) > max_rows
        else frame
    )
    columns = [feature for feature in ranked_features if feature in sample.columns]
    correlation = sample[columns].corr(method="spearman").abs().fillna(0.0)
    selected: list[str] = []
    for feature in ranked_features:
        if feature not in correlation.columns:
            raise ValueError(f"Missing ranked feature column: {feature}")
        if len(selected) == k:
            break
        if all(
            float(correlation.loc[feature, chosen]) <= max_abs_corr
            for chosen in selected
        ):
            selected.append(feature)
    if len(selected) < k:
        raise ValueError(
            f"Only {len(selected)} non-redundant features found, need {k}"
        )
    return selected


def feature_indices(
    features: list[str],
    *,
    all_features: list[str] | None = None,
) -> np.ndarray:
    """Map canonical feature names to column positions in a prepared matrix."""
    base = list(all_features or FEATURE_COLUMNS)
    index = {name: position for position, name in enumerate(base)}
    missing = [name for name in features if name not in index]
    if missing:
        raise ValueError("Unknown feature columns: " + ", ".join(missing))
    return np.asarray([index[name] for name in features], dtype=np.intp)


def predict_in_chunks(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    features: np.ndarray,
    column_indices: np.ndarray,
    *,
    chunk_rows: int = 200_000,
) -> np.ndarray:
    """Run a predict function over a large matrix without materialising a copy."""
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be positive")
    parts: list[np.ndarray] = []
    for start in range(0, len(features), chunk_rows):
        block = features[start : start + chunk_rows][:, column_indices]
        parts.append(np.asarray(predict_fn(block), dtype=np.float64))
    if not parts:
        return np.empty(0, dtype=np.float64)
    return np.concatenate(parts)


def group_metrics(
    frame: pd.DataFrame,
    probabilities: np.ndarray,
    threshold: float,
    group_column: str,
) -> list[dict[str, Any]]:
    """Compute attack recall / benign alarm rate for each group.

    Groups with attacks report recall; groups without attacks report the
    predicted-positive rate as a false-positive rate.  The frame index must be
    aligned with ``probabilities``.
    """
    values = np.asarray(probabilities)
    if len(values) != len(frame):
        raise ValueError("probabilities and frame must have the same length")
    rows: list[dict[str, Any]] = []
    for value, group in frame.groupby(group_column, observed=True, sort=False):
        index = group.index.to_numpy()
        labels = group["binary_label"].to_numpy(dtype=np.int8)
        probs = values[index]
        predicted = (probs >= threshold).astype(np.int8)
        attacks = int(labels.sum())
        if attacks == 0:
            rows.append(
                {
                    "group": str(value),
                    "rows": int(len(labels)),
                    "attacks": 0,
                    "predicted_positive_rate": float(predicted.mean()),
                    "fpr": float(predicted.mean()),
                    "mean_probability": float(probs.mean()),
                }
            )
            continue
        tp = int(((predicted == 1) & (labels == 1)).sum())
        fn = int(((predicted == 0) & (labels == 1)).sum())
        fp = int(((predicted == 1) & (labels == 0)).sum())
        tn = int(((predicted == 0) & (labels == 0)).sum())
        rows.append(
            {
                "group": str(value),
                "rows": int(len(labels)),
                "attacks": attacks,
                "detected": tp,
                "recall": float(tp / max(tp + fn, 1)),
                "fpr": float(fp / max(fp + tn, 1)),
                "predicted_positive_rate": float(predicted.mean()),
                "mean_probability": float(probs.mean()),
            }
        )
    return rows


def top_importances(
    features: list[str],
    importance: np.ndarray,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    order = np.argsort(np.asarray(importance))[::-1][:limit]
    return [
        {"feature": features[int(position)], "importance": float(importance[position])}
        for position in order
    ]
