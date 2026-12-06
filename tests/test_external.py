"""Tests for the external-dataset sampler and evaluator."""
from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from src.flowclassifier.config import load_config
from src.flowclassifier.external_eval import evaluate_external
from src.flowclassifier.ingest import sample_external
from src.flowclassifier.schema import FEATURE_COLUMNS, RAW_FEATURES


def _write_raw_csv(path, rows: int) -> None:
    data = {column: np.zeros(rows) for column in RAW_FEATURES}
    data["Protocol"] = np.full(rows, 6)
    data["Flow ID"] = [f"10.0.0.1-10.0.0.2-{1000 + i}-80-6" for i in range(rows)]
    data["Timestamp"] = pd.date_range("2018-02-20 10:00:00", periods=rows, freq="s")
    data["Label"] = ["BENIGN", "DDoS"] * (rows // 2) + ["BENIGN"] * (rows % 2)
    pd.DataFrame(data).to_csv(path, index=False)


def test_sample_and_evaluate_external(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    _write_raw_csv(raw_dir / "day.csv", 4)

    cfg = load_config()
    sample_path = tmp_path / "sample.parquet"
    report = sample_external(
        cfg,
        name="unit-test",
        pattern=str(raw_dir / "*.csv"),
        per_file_rows=4,
        output=sample_path,
        seed=7,
    )
    assert report["rows"] == 4
    assert report["attack"] == 2

    frame = pd.read_parquet(sample_path)
    assert set(FEATURE_COLUMNS).issubset(frame.columns)
    assert set(["binary_label", "original_label", "source_file", "date"]).issubset(frame.columns)

    rng = np.random.default_rng(0)
    model = RandomForestClassifier(n_estimators=3, random_state=0)
    model.fit(rng.random((20, len(FEATURE_COLUMNS))), np.arange(20) % 2)
    artifact = {
        "model": model,
        "calibrator": None,
        "features": FEATURE_COLUMNS,
        "sentinel": -999.0,
        "default_threshold": 0.5,
        "model_version": "unit-test-model",
        "train_rows": 20,
        "test_rows": 4,
        "metrics": {},
    }
    model_path = tmp_path / "model.joblib"
    joblib.dump(artifact, model_path)

    out_dir = tmp_path / "eval"
    results = evaluate_external(
        cfg,
        data_path=sample_path,
        model_paths=[model_path],
        out_dir=out_dir,
        chunk_rows=2,
    )
    assert results["data"]["rows"] == 4
    assert "unit-test-model" in results["models"]
    assert (out_dir / "results.json").exists()
    assert json.loads((out_dir / "results.json").read_text(encoding="utf-8"))["data"]["rows"] == 4
