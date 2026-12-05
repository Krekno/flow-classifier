import numpy as np
import pandas as pd

from src.flowclassifier.config import enabled_datasets, load_config
from src.flowclassifier.ingest import _split_day_case, feature_select_sql, timestamp_expr
from src.flowclassifier.schema import FEATURE_COLUMNS


def test_default_config_enables_two_datasets():
    cfg = load_config()
    assert list(enabled_datasets(cfg)) == ["cic-ids-2017", "cic-unsw-nb15"]


def test_feature_select_sql_has_all_features():
    sql = feature_select_sql()
    for feature in FEATURE_COLUMNS:
        assert f'AS "{feature}"' in sql


def test_timestamp_expressions():
    assert "TRY_CAST" in timestamp_expr(None)
    assert "TRY_STRPTIME" in timestamp_expr("%d/%m/%Y %I:%M:%S %p")
    assert "%d/%m/%Y" in timestamp_expr("%d/%m/%Y %I:%M:%S %p")


def test_day_split_case_uses_configured_dates():
    cfg = load_config()
    case = _split_day_case(cfg)
    assert "2017-07-06" in case
    assert "2017-07-07" in case
    assert "2015-02-17" in case
    assert "2015-02-18" in case
    assert "split_time" in case
