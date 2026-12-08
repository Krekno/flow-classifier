"""Tests for the isolated Energy-based Flow Classifier experiment."""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
import pytest

from src.flowclassifier.efc_experiment import (
    FEATURE_COLUMNS,
    SENTINEL,
    _efc_energies,
    _impute,
    _reference_values,
    _to_score,
    run_efc_experiment,
)
from src.flowclassifier.config import load_config

efc = pytest.importorskip("efc")


def _synthetic_frame(rows: int = 600, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data = {column: rng.normal(size=rows) for column in FEATURE_COLUMNS}
    data["protocol"] = rng.choice([6, 17], size=rows)
    labels = np.tile(np.array([0, 1], dtype=np.int8), rows // 2)
    data["binary_label"] = labels
    data["original_label"] = np.where(labels == 0, "BENIGN", "DoS")
    half = rows // 2
    data["dataset"] = ["cic-ids-2017"] * half + ["cic-unsw-nb15"] * (rows - half)
    data["source_file"] = ["day.csv"] * rows
    data["date"] = ["2017-07-03"] * rows
    data["split_time"] = [["train", "val", "test"][min(i * 3 // rows, 2)] for i in range(rows)]
    data["split_day"] = data["split_time"]
    return pd.DataFrame(data)


def _date_frame(seed: int = 0) -> pd.DataFrame:
    """Three days: Mon/Tue benign (plus Tue attacks) and a Wed test day."""
    rng = np.random.default_rng(seed)
    rows = 900
    data = {column: rng.normal(size=rows) for column in FEATURE_COLUMNS}
    data["protocol"] = rng.choice([6, 17], size=rows)
    dates = np.repeat(["2017-07-03", "2017-07-04", "2017-07-05"], rows // 3)
    data["date"] = dates
    labels = np.zeros(rows, dtype=np.int8)
    labels[500:600] = 1  # Tuesday attacks
    labels[750:900] = 1  # Wednesday attacks
    data["binary_label"] = labels
    data["original_label"] = np.where(labels == 0, "BENIGN", "DoS")
    data["dataset"] = "cic-ids-2017"
    data["source_file"] = "day.csv"
    data["split_time"] = "train"
    data["split_day"] = "train"
    return pd.DataFrame(data)


def test_reference_values_and_impute():
    X = np.array([[6.0, SENTINEL], [6.0, 3.0], [17.0, 4.0]])
    reference = _reference_values(X, protocol_index=0)
    assert reference[0] == 6.0
    assert reference[1] == 3.5
    filled = _impute(X, reference)
    assert filled[0, 1] == 3.5


def test_to_score_is_monotone_and_bounded():
    benign = np.array([1.0, 2.0, 3.0])
    energies = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    scores = _to_score(energies, benign)
    assert np.all(np.diff(scores) >= 0)
    assert scores.min() >= 0.0
    assert scores.max() <= 1.0
    assert scores[-1] == 1.0


def test_efc_energies_are_finite():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(300, len(FEATURE_COLUMNS)))
    X[:, FEATURE_COLUMNS.index("protocol")] = 6
    reference = _reference_values(X, FEATURE_COLUMNS.index("protocol"))
    X = _impute(X, reference)
    y = np.zeros(len(X), dtype=np.int8)

    clf = efc.EnergyBasedFlowClassifier(n_bins=5, cutoff_quantile=0.99, n_jobs=1)
    clf.fit(X[:200], y[:200], base_class=0, categorical_columns=[FEATURE_COLUMNS.index("protocol")])
    energies = _efc_energies(clf, X)
    assert energies.shape == (len(X),)
    assert np.isfinite(energies).all()


def test_run_efc_experiment_end_to_end(tmp_path):
    frame = _synthetic_frame()
    data_path = tmp_path / "dataset.parquet"
    frame.to_parquet(data_path, index=False)

    out_dir = tmp_path / "experiments"
    report_dir = tmp_path / "reports"
    results = run_efc_experiment(
        load_config(),
        split="time",
        max_train_benign=100,
        max_eval_rows=100,
        n_bins=5,
        cutoff_quantile=0.99,
        target_fpr=0.01,
        external=None,
        data_path=data_path,
        out_dir=out_dir,
        report_dir=report_dir,
        seed=7,
    )

    assert results["test"]["at_threshold"]["rows"] > 0
    version = results["version"]
    artifact_path = out_dir / version / "model.joblib"
    assert artifact_path.exists()
    assert (report_dir / "runs" / f"{version}.md").exists()
    assert (report_dir / "latest.md").exists()

    artifact = joblib.load(artifact_path)
    assert artifact["kind"] == "efc"
    assert artifact["features"] == FEATURE_COLUMNS
    assert artifact["threshold"] > 0


def test_run_efc_experiment_lodo_filtering(tmp_path):
    frame = _synthetic_frame()
    data_path = tmp_path / "dataset.parquet"
    frame.to_parquet(data_path, index=False)

    results = run_efc_experiment(
        load_config(),
        split="time",
        max_train_benign=100,
        max_eval_rows=100,
        n_bins=5,
        cutoff_quantile=0.99,
        target_fpr=0.01,
        external=None,
        data_path=data_path,
        out_dir=tmp_path / "experiments",
        report_dir=tmp_path / "reports",
        seed=7,
        train_datasets=["cic-ids-2017"],
        eval_datasets=["cic-unsw-nb15"],
    )

    assert results["protocol"]["train_datasets"] == ["cic-ids-2017"]
    assert results["protocol"]["eval_datasets"] == ["cic-unsw-nb15"]
    assert results["test"]["at_threshold"]["rows"] > 0
    assert "cic-unsw-nb15" in results["test"]["per_group"]["by_dataset"]


def test_run_efc_experiment_date_window(tmp_path):
    frame = _date_frame()
    data_path = tmp_path / "dataset.parquet"
    frame.to_parquet(data_path, index=False)

    results = run_efc_experiment(
        load_config(),
        max_train_benign=50,
        max_eval_rows=1_000,
        n_bins=5,
        cutoff_quantile=0.99,
        target_fpr=0.01,
        external=None,
        data_path=data_path,
        out_dir=tmp_path / "experiments",
        report_dir=tmp_path / "reports",
        seed=7,
        train_datasets=["cic-ids-2017"],
        eval_datasets=["cic-ids-2017"],
        train_dates=["2017-07-03", "2017-07-04"],
        test_dates=["2017-07-05"],
        val_frac=0.2,
        include_train_date_attacks=True,
    )

    protocol = results["protocol"]
    assert protocol["mode"] == "date_window"
    assert protocol["calibration"] == "holdout"
    assert protocol["train_dates"] == ["2017-07-03", "2017-07-04"]
    assert protocol["test_dates"] == ["2017-07-05"]
    assert protocol["include_train_date_attacks"] is True

    by_date = {
        row["name"]: row for row in results["test"]["per_group"]["by_date"]
    }
    # Test includes Wednesday (all rows) and Tuesday attacks, not Tuesday benign.
    assert set(by_date) == {"2017-07-04", "2017-07-05"}
    assert by_date["2017-07-04"]["positives"] == 100
    assert by_date["2017-07-04"]["negatives"] == 0
    assert results["test"]["at_threshold"]["rows"] == 400
