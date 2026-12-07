"""Tests for cross-dataset feature-ablation helpers."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.run_cross_dataset_ablation import load_target
from src.flowclassifier.cross_dataset import (
    feature_indices,
    group_metrics,
    load_deduplicated_source,
    predict_in_chunks,
    select_top_k_features,
    select_top_k_pruned_features,
    stratified_train_val_split,
)
from src.flowclassifier.schema import FEATURE_COLUMNS


def test_feature_indices_follow_canonical_order() -> None:
    assert feature_indices(["flow_duration", "protocol"]).tolist() == [0, 76]


def test_select_top_k_prefers_strong_feature() -> None:
    rng = np.random.default_rng(0)
    labels = np.repeat([0, 1], 60)
    frame = pd.DataFrame(
        {
            "binary_label": labels,
            "flow_duration": np.where(labels == 1, 100.0, 10.0)
            + rng.normal(0, 0.5, len(labels)),
            "packet_length_mean": rng.normal(0, 1, len(labels)),
            "fwd_init_win_bytes": rng.normal(0, 1, len(labels)),
        }
    )

    selected, stats = select_top_k_features(frame, k=1, max_rows=len(frame))

    assert selected == ["flow_duration"]
    assert stats.iloc[0]["feature"] == "flow_duration"
    assert stats.iloc[0]["rank_biserial"] > 0.9


def test_pruned_selection_drops_near_duplicates() -> None:
    rng = np.random.default_rng(1)
    base = rng.normal(0, 1, 200)
    frame = pd.DataFrame(
        {
            "flow_duration": base,
            "packet_length_mean": base * 2.0 + 1.0,
            "fwd_init_win_bytes": rng.normal(0, 1, 200),
        }
    )
    ranked = ["flow_duration", "packet_length_mean", "fwd_init_win_bytes"]

    selected = select_top_k_pruned_features(
        frame, ranked, k=2, max_abs_corr=0.9
    )

    assert selected == ["flow_duration", "fwd_init_win_bytes"]


def test_group_metrics_reports_recall_and_fpr() -> None:
    frame = pd.DataFrame(
        {
            "binary_label": [0, 0, 1, 1, 0, 1],
            "date": ["a", "a", "a", "b", "b", "b"],
        }
    )
    probabilities = np.array([0.1, 0.2, 0.9, 0.4, 0.1, 0.8])

    rows = {row["group"]: row for row in group_metrics(frame, probabilities, 0.5, "date")}

    assert rows["a"]["attacks"] == 1
    assert rows["a"]["recall"] == pytest.approx(1.0)
    assert rows["a"]["fpr"] == pytest.approx(0.0)
    assert rows["b"]["attacks"] == 2
    assert rows["b"]["recall"] == pytest.approx(0.5)
    assert rows["b"]["fpr"] == pytest.approx(0.0)


def test_group_metrics_benign_only_group_uses_fpr() -> None:
    frame = pd.DataFrame({"binary_label": [0, 0], "date": ["a", "a"]})
    rows = group_metrics(frame, np.array([0.1, 0.9]), 0.5, "date")
    assert rows[0]["attacks"] == 0
    assert rows[0]["fpr"] == pytest.approx(0.5)


def test_predict_in_chunks_matches_full_prediction() -> None:
    matrix = np.arange(40, dtype=float).reshape(20, 2)
    calls: list[int] = []

    def predict(block: np.ndarray) -> np.ndarray:
        calls.append(len(block))
        return block.sum(axis=1)

    result = predict_in_chunks(predict, matrix, np.array([0, 1]), chunk_rows=6)

    np.testing.assert_allclose(result, matrix.sum(axis=1))
    assert calls == [6, 6, 6, 2]


def test_stratified_split_preserves_class_balance() -> None:
    frame = pd.DataFrame(
        {"binary_label": [0] * 90 + [1] * 10, "value": np.arange(100)}
    )
    train, val = stratified_train_val_split(frame, val_frac=0.2, seed=7)

    assert len(train) == 80
    assert len(val) == 20
    assert val["binary_label"].mean() == pytest.approx(0.1)


def _target_frame(dataset: str, durations: list[float], labels: list[int]) -> pd.DataFrame:
    data = {column: 0.0 for column in FEATURE_COLUMNS}
    data.update(
        {
            "dataset": [dataset] * len(durations),
            "timestamp": pd.to_datetime(
                [f"2020-01-01 00:00:{index:02d}" for index in range(len(durations))]
            ),
            "flow_duration": durations,
            "binary_label": labels,
            "original_label": ["BENIGN" if label == 0 else "Attack" for label in labels],
            "source_file": ["file.csv"] * len(durations),
            "date": ["2020-01-01"] * len(durations),
            "split_day": ["test"] * len(durations),
        }
    )
    return pd.DataFrame(data)


def test_load_target_removes_source_overlap(tmp_path) -> None:
    source = _target_frame("source", [1.0, 2.0], [0, 1])
    target = _target_frame("target", [1.0, 3.0, 4.0], [0, 1, 0])
    source_path = tmp_path / "source.parquet"
    target_path = tmp_path / "target.parquet"
    source.to_parquet(source_path)
    target.to_parquet(target_path)

    loaded, report = load_target(
        target_path,
        "target",
        exclude_source_path=source_path,
        exclude_source_dataset="source",
    )

    assert report["raw_rows"] == 3
    assert report["removed_rows"] == 1
    assert report["removed_benign"] == 1
    assert report["removed_attacks"] == 0
    assert loaded["flow_duration"].tolist() == [3.0, 4.0]


def test_load_deduplicated_source_drops_conflicts(tmp_path) -> None:
    frame = pd.DataFrame(
        {
            "dataset": ["test"] * 5,
            "timestamp": pd.to_datetime(
                [
                    "2020-01-01 00:00:00",
                    "2020-01-01 00:00:01",
                    "2020-01-01 00:00:02",
                    "2020-01-01 00:00:03",
                    "2020-01-01 00:00:04",
                ]
            ),
            "flow_duration": [1.0, 1.0, 3.0, 3.0, 5.0],
            "packet_length_mean": [2.0, 2.0, 4.0, 4.0, 6.0],
            "binary_label": [0, 0, 1, 0, 1],
        }
    )
    path = tmp_path / "source.parquet"
    frame.to_parquet(path)

    loaded, report = load_deduplicated_source(
        path,
        dataset="test",
        feature_columns=["flow_duration", "packet_length_mean"],
    )

    assert report["raw_rows"] == 5
    assert report["unique_hashes"] == 3
    assert report["conflicting_groups"] == 1
    assert report["rows"] == 2
    assert sorted(loaded["flow_duration"].tolist()) == [1.0, 5.0]
