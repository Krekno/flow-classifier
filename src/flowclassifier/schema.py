"""Canonical feature schema and label handling.

CIC-IDS2017 and CIC-UNSW-NB15 were both produced by CICFlowMeter and use the
same feature names.  We keep a single canonical list so later sources (2018,
2019) can be added through explicit name mappings.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

# Raw feature names exactly as they appear in the CICFlowMeter CSVs.
RAW_FEATURES: list[str] = [
    "Flow Duration",
    "Total Fwd Packet",
    "Total Bwd packets",
    "Total Length of Fwd Packet",
    "Total Length of Bwd Packet",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Fwd Packet Length Std",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Bwd Packet Length Std",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Flow IAT Min",
    "Fwd IAT Total",
    "Fwd IAT Mean",
    "Fwd IAT Std",
    "Fwd IAT Max",
    "Fwd IAT Min",
    "Bwd IAT Total",
    "Bwd IAT Mean",
    "Bwd IAT Std",
    "Bwd IAT Max",
    "Bwd IAT Min",
    "Fwd PSH Flags",
    "Bwd PSH Flags",
    "Fwd URG Flags",
    "Bwd URG Flags",
    "Fwd Header Length",
    "Bwd Header Length",
    "Fwd Packets/s",
    "Bwd Packets/s",
    "Packet Length Min",
    "Packet Length Max",
    "Packet Length Mean",
    "Packet Length Std",
    "Packet Length Variance",
    "FIN Flag Count",
    "SYN Flag Count",
    "RST Flag Count",
    "PSH Flag Count",
    "ACK Flag Count",
    "URG Flag Count",
    "CWR Flag Count",
    "ECE Flag Count",
    "Down/Up Ratio",
    "Average Packet Size",
    "Fwd Segment Size Avg",
    "Bwd Segment Size Avg",
    "Fwd Bytes/Bulk Avg",
    "Fwd Packet/Bulk Avg",
    "Fwd Bulk Rate Avg",
    "Bwd Bytes/Bulk Avg",
    "Bwd Packet/Bulk Avg",
    "Bwd Bulk Rate Avg",
    "Subflow Fwd Packets",
    "Subflow Fwd Bytes",
    "Subflow Bwd Packets",
    "Subflow Bwd Bytes",
    "FWD Init Win Bytes",
    "Bwd Init Win Bytes",
    "Fwd Act Data Pkts",
    "Fwd Seg Size Min",
    "Active Mean",
    "Active Std",
    "Active Max",
    "Active Min",
    "Idle Mean",
    "Idle Std",
    "Idle Max",
    "Idle Min",
]

RAW_TO_CANONICAL: dict[str, str] = {
    "Flow Duration": "flow_duration",
    "Total Fwd Packet": "total_fwd_packets",
    "Total Bwd packets": "total_backward_packets",
    "Total Length of Fwd Packet": "total_length_of_fwd_packets",
    "Total Length of Bwd Packet": "total_length_of_bwd_packets",
    "Fwd Packet Length Max": "fwd_packet_length_max",
    "Fwd Packet Length Min": "fwd_packet_length_min",
    "Fwd Packet Length Mean": "fwd_packet_length_mean",
    "Fwd Packet Length Std": "fwd_packet_length_std",
    "Bwd Packet Length Max": "bwd_packet_length_max",
    "Bwd Packet Length Min": "bwd_packet_length_min",
    "Bwd Packet Length Mean": "bwd_packet_length_mean",
    "Bwd Packet Length Std": "bwd_packet_length_std",
    "Flow Bytes/s": "flow_bytes_per_s",
    "Flow Packets/s": "flow_packets_per_s",
    "Flow IAT Mean": "flow_iat_mean",
    "Flow IAT Std": "flow_iat_std",
    "Flow IAT Max": "flow_iat_max",
    "Flow IAT Min": "flow_iat_min",
    "Fwd IAT Total": "fwd_iat_total",
    "Fwd IAT Mean": "fwd_iat_mean",
    "Fwd IAT Std": "fwd_iat_std",
    "Fwd IAT Max": "fwd_iat_max",
    "Fwd IAT Min": "fwd_iat_min",
    "Bwd IAT Total": "bwd_iat_total",
    "Bwd IAT Mean": "bwd_iat_mean",
    "Bwd IAT Std": "bwd_iat_std",
    "Bwd IAT Max": "bwd_iat_max",
    "Bwd IAT Min": "bwd_iat_min",
    "Fwd PSH Flags": "fwd_psh_flags",
    "Bwd PSH Flags": "bwd_psh_flags",
    "Fwd URG Flags": "fwd_urg_flags",
    "Bwd URG Flags": "bwd_urg_flags",
    "Fwd Header Length": "fwd_header_length",
    "Bwd Header Length": "bwd_header_length",
    "Fwd Packets/s": "fwd_packets_per_s",
    "Bwd Packets/s": "bwd_packets_per_s",
    "Packet Length Min": "packet_length_min",
    "Packet Length Max": "packet_length_max",
    "Packet Length Mean": "packet_length_mean",
    "Packet Length Std": "packet_length_std",
    "Packet Length Variance": "packet_length_variance",
    "FIN Flag Count": "fin_flag_count",
    "SYN Flag Count": "syn_flag_count",
    "RST Flag Count": "rst_flag_count",
    "PSH Flag Count": "psh_flag_count",
    "ACK Flag Count": "ack_flag_count",
    "URG Flag Count": "urg_flag_count",
    "CWR Flag Count": "cwr_flag_count",
    "ECE Flag Count": "ece_flag_count",
    "Down/Up Ratio": "down_up_ratio",
    "Average Packet Size": "average_packet_size",
    "Fwd Segment Size Avg": "fwd_segment_size_avg",
    "Bwd Segment Size Avg": "bwd_segment_size_avg",
    "Fwd Bytes/Bulk Avg": "fwd_bytes_per_bulk_avg",
    "Fwd Packet/Bulk Avg": "fwd_packet_per_bulk_avg",
    "Fwd Bulk Rate Avg": "fwd_bulk_rate_avg",
    "Bwd Bytes/Bulk Avg": "bwd_bytes_per_bulk_avg",
    "Bwd Packet/Bulk Avg": "bwd_packet_per_bulk_avg",
    "Bwd Bulk Rate Avg": "bwd_bulk_rate_avg",
    "Subflow Fwd Packets": "subflow_fwd_packets",
    "Subflow Fwd Bytes": "subflow_fwd_bytes",
    "Subflow Bwd Packets": "subflow_bwd_packets",
    "Subflow Bwd Bytes": "subflow_bwd_bytes",
    "FWD Init Win Bytes": "fwd_init_win_bytes",
    "Bwd Init Win Bytes": "bwd_init_win_bytes",
    "Fwd Act Data Pkts": "fwd_act_data_pkts",
    "Fwd Seg Size Min": "fwd_seg_size_min",
    "Active Mean": "active_mean",
    "Active Std": "active_std",
    "Active Max": "active_max",
    "Active Min": "active_min",
    "Idle Mean": "idle_mean",
    "Idle Std": "idle_std",
    "Idle Max": "idle_max",
    "Idle Min": "idle_min",
}

PROTOCOL_RAW = "Protocol"
PROTOCOL_CANONICAL = "protocol"

FEATURE_COLUMNS: list[str] = [
    RAW_TO_CANONICAL[name] for name in RAW_FEATURES
] + [PROTOCOL_CANONICAL]

RAW_COLUMNS: list[str] = RAW_FEATURES + [PROTOCOL_RAW]

LABEL_RAW = "Label"
FLOW_ID_RAW = "Flow ID"
TIMESTAMP_RAW = "Timestamp"

METADATA_COLUMNS = [
    "dataset",
    "source_file",
    "timestamp",
    "date",
    "flow_id",
    "original_label",
    "binary_label",
    "row_hash",
    "split_time",
    "split_day",
]

BENIGN_TOKENS = {"benign"}


def _normalise_label(value: object) -> str:
    return re.sub(r"\s+", " ", str(value).strip()).lower()


def binary_label_from_text(values: pd.Series | list | tuple | np.ndarray) -> np.ndarray:
    """Map original labels to 0 (benign) / 1 (attack).

    Every non-benign label, including the CIC-IDS2017 ``- Attempted`` variants,
    is treated as an attack.  Callers that want attempted traffic as negative
    can filter on ``original_label`` before calling this helper.
    """
    series = pd.Series(values, dtype="object")
    benign = series.map(_normalise_label).isin(BENIGN_TOKENS)
    return (~benign).astype("int8").to_numpy()


def is_benign(value: object) -> bool:
    return _normalise_label(value) in BENIGN_TOKENS


def validate_raw_columns(columns: list[str], *, require_protocol: bool = True) -> None:
    """Raise a clear error if a raw CICFlowMeter table is missing columns."""
    present = set(columns)
    required = RAW_FEATURES + ([PROTOCOL_RAW] if require_protocol else [])
    missing = [name for name in required if name not in present]
    if missing:
        raise ValueError(
            "Missing required raw columns: " + ", ".join(missing[:20])
            + (" ..." if len(missing) > 20 else "")
        )


def canonicalize_frame(df: pd.DataFrame, *, copy: bool = True) -> pd.DataFrame:
    """Return a frame whose feature columns use canonical names.

    Raw CICFlowMeter columns are renamed; already-canonical columns are kept.
    Extra columns pass through untouched.
    """
    out = df.copy() if copy else df
    rename: dict[str, str] = {}
    for raw, canonical in RAW_TO_CANONICAL.items():
        if raw in out.columns and canonical not in out.columns:
            rename[raw] = canonical
    if PROTOCOL_RAW in out.columns and PROTOCOL_CANONICAL not in out.columns:
        rename[PROTOCOL_RAW] = PROTOCOL_CANONICAL
    if rename:
        out = out.rename(columns=rename)
    return out


def prepare_features(
    df: pd.DataFrame,
    *,
    sentinel: float = -999.0,
    require_all: bool = True,
    feature_columns: list[str] | None = None,
) -> np.ndarray:
    """Build a float32 model matrix from raw or canonical columns.

    ``inf``/-``inf`` values are replaced by ``NaN`` and then by a fixed sentinel.
    A sentinel is used instead of relying on version-specific RandomForest NaN
    handling, which also makes inference deterministic.  ``feature_columns``
    allows a persisted artifact to define its own order.
    """
    columns = list(feature_columns) if feature_columns is not None else FEATURE_COLUMNS
    out = canonicalize_frame(df)
    missing = [name for name in columns if name not in out.columns]
    if missing and require_all:
        raise ValueError(
            "Missing required feature columns: " + ", ".join(missing)
        )
    X = out[[name for name in columns if name in out.columns]].copy()
    for column in X.columns:
        if X[column].dtype == object or str(X[column].dtype).startswith("string"):
            X[column] = pd.to_numeric(X[column], errors="coerce")
    X = X.astype("float64")
    X = X.replace([np.inf, -np.inf], np.nan)
    X = X.fillna(sentinel)
    return X.astype("float32").to_numpy()


def feature_index() -> dict[str, int]:
    return {name: i for i, name in enumerate(FEATURE_COLUMNS)}
