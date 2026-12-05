import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression

from src.flowclassifier.predict import FlowScorer
from src.flowclassifier.schema import FEATURE_COLUMNS


def _synthetic_frame(rows: int = 120, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(rows, len(FEATURE_COLUMNS))).astype("float32")
    y = (X[:, 0] + X[:, 1] > 0).astype("int8")
    frame = pd.DataFrame(X, columns=FEATURE_COLUMNS)
    frame["binary_label"] = y
    return frame


def test_flow_scorer_round_trip(tmp_path):
    frame = _synthetic_frame()
    model = RandomForestClassifier(
        n_estimators=5, max_depth=4, min_samples_leaf=2, random_state=0, n_jobs=1
    )
    X = frame[FEATURE_COLUMNS].to_numpy()
    model.fit(X, frame["binary_label"].to_numpy())
    p = model.predict_proba(X)[:, 1]
    cal = IsotonicRegression(out_of_bounds="clip")
    cal.fit(p, frame["binary_label"])

    artifact = {
        "model": model,
        "calibrator": cal,
        "features": FEATURE_COLUMNS,
        "sentinel": -999.0,
        "default_threshold": 0.5,
        "model_version": "test",
        "thresholds": {},
    }
    path = tmp_path / "model.joblib"
    joblib.dump(artifact, path)

    scorer = FlowScorer(path)
    record = {name: 1.0 for name in FEATURE_COLUMNS}
    result = scorer.score_one(record)
    assert 0.0 <= result["attack_probability"] <= 1.0
    assert result["attack_label"] in (0, 1)
    assert result["model_version"] == "test"

    scored = scorer.score_frame(frame[FEATURE_COLUMNS].head(10))
    assert "attack_probability" in scored.columns
    assert "attack_label" in scored.columns
    assert len(scored) == 10

    meta = scorer.metadata()
    assert meta["threshold"] == 0.5
    json.dumps(meta)

    event = scorer.score_event(record, flow_id="abc", timestamp="2026-01-01T00:00:00Z")
    assert event["flow_id"] == "abc"
    assert event["flow_label"] in (0, 1)
    assert 0.0 <= event["flow_attack_probability"] <= 1.0
    assert event["flow_model_version"] == "test"
    json.dumps(event)


def test_flow_scorer_accepts_raw_names(tmp_path):
    from src.flowclassifier.schema import RAW_FEATURES

    frame = _synthetic_frame()
    model = RandomForestClassifier(n_estimators=3, max_depth=3, random_state=0, n_jobs=1)
    model.fit(frame[FEATURE_COLUMNS].to_numpy(), frame["binary_label"].to_numpy())
    artifact = {
        "model": model,
        "calibrator": None,
        "features": FEATURE_COLUMNS,
        "sentinel": -999.0,
        "default_threshold": 0.5,
        "model_version": "test",
        "thresholds": {},
    }
    path = tmp_path / "model.joblib"
    joblib.dump(artifact, path)
    record = {name: 1.0 for name in RAW_FEATURES}
    record["Protocol"] = 6.0
    result = FlowScorer(path).score_one(record)
    assert result["attack_label"] in (0, 1)
