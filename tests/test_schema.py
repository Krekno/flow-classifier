import numpy as np
import pandas as pd
import pytest

from src.flowclassifier.schema import (
    FEATURE_COLUMNS,
    PROTOCOL_CANONICAL,
    RAW_FEATURES,
    RAW_TO_CANONICAL,
    binary_label_from_text,
    canonicalize_frame,
    prepare_features,
    validate_raw_columns,
)


def test_feature_schema_is_complete():
    assert len(RAW_FEATURES) == 76
    assert len(set(RAW_FEATURES)) == 76
    assert len(FEATURE_COLUMNS) == 77
    assert FEATURE_COLUMNS[-1] == PROTOCOL_CANONICAL
    assert set(RAW_TO_CANONICAL) == set(RAW_FEATURES)
    assert len(set(FEATURE_COLUMNS)) == 77


def test_validate_raw_columns():
    validate_raw_columns(RAW_FEATURES + ["Protocol"])
    with pytest.raises(ValueError, match="Missing required raw columns"):
        validate_raw_columns(RAW_FEATURES)


def test_binary_labels():
    labels = ["BENIGN", "Benign", " benign ", "DoS Hulk", "DoS Hulk - Attempted", "Portscan"]
    assert binary_label_from_text(labels).tolist() == [0, 0, 0, 1, 1, 1]


def test_prepare_features_handles_inf_and_raw_names():
    row = {name: 1.0 for name in RAW_FEATURES}
    row["Protocol"] = 6.0
    row["Flow Bytes/s"] = np.inf
    row["Flow Duration"] = np.nan
    df = pd.DataFrame([row])
    X = prepare_features(df, sentinel=-999.0)
    assert X.shape == (1, 77)
    assert X.dtype == np.float32
    index = {name: i for i, name in enumerate(FEATURE_COLUMNS)}
    assert X[0, index["flow_bytes_per_s"]] == -999.0
    assert X[0, index["flow_duration"]] == -999.0
    assert X[0, index["protocol"]] == 6.0


def test_canonicalize_frame_keeps_extra_columns():
    row = {name: 1.0 for name in RAW_FEATURES}
    row["Protocol"] = 6.0
    row["Label"] = "BENIGN"
    df = canonicalize_frame(pd.DataFrame([row]))
    assert "flow_duration" in df.columns
    assert "Flow Duration" not in df.columns
    assert df.loc[0, "Label"] == "BENIGN"
