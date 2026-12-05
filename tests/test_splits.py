from pathlib import Path

import pytest

from src.flowclassifier.config import load_config
from src.flowclassifier.ingest import verify_splits

DATASET = Path(__file__).resolve().parents[1] / "data" / "processed" / "dataset.parquet"


@pytest.mark.skipif(not DATASET.exists(), reason="run `pipeline` first")
def test_splits_have_no_duplicate_leakage():
    for split in ("time", "day"):
        report = verify_splits(load_config(), split=split)
        assert report["ok"]
        assert report["overlapping_hashes"] == 0
        assert report["cross_dataset_hashes"] == 0
        for row in report["summary"]:
            assert row["rows"] == row["unique_rows"]
