"""Tests for feature-to-label correlation diagnostics."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.flowclassifier.feature_label import (
    DatasetInfo,
    attack_type_stats,
    canonical_attack_type,
    compare_feature_label_stats,
    dataset_info,
    feature_label_stats,
    write_markdown_report,
)


@pytest.fixture()
def frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "binary_label": [0, 0, 0, 1, 1, 1],
            "higher_is_malicious": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            "lower_is_malicious": [5.0, 4.0, 3.0, 2.0, 1.0, 0.0],
            "constant": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
            "with_sentinel": [0.0, 1.0, -999.0, 3.0, 4.0, 5.0],
        }
    )


def test_rank_biserial_direction(frame: pd.DataFrame) -> None:
    stats = feature_label_stats(
        frame,
        features=["higher_is_malicious", "lower_is_malicious"],
    ).set_index("feature")

    assert stats.loc["higher_is_malicious", "auc"] == pytest.approx(1.0)
    assert stats.loc["higher_is_malicious", "rank_biserial"] == pytest.approx(1.0)
    assert stats.loc["higher_is_malicious", "spearman"] > 0.8

    assert stats.loc["lower_is_malicious", "auc"] == pytest.approx(0.0)
    assert stats.loc["lower_is_malicious", "rank_biserial"] == pytest.approx(-1.0)
    assert stats.loc["lower_is_malicious", "spearman"] < -0.8


def test_constant_feature_is_nan(frame: pd.DataFrame) -> None:
    stats = feature_label_stats(frame, features=["constant"]).iloc[0]
    assert np.isnan(stats["auc"])
    assert np.isnan(stats["rank_biserial"])
    assert np.isnan(stats["spearman"])


def test_sentinel_is_treated_as_missing(frame: pd.DataFrame) -> None:
    stats = feature_label_stats(frame, features=["with_sentinel"]).iloc[0]
    assert stats["n"] == 5
    assert stats["coverage"] == pytest.approx(5 / 6)
    assert stats["missing_benign"] == pytest.approx(1 / 3)
    assert stats["missing_malicious"] == pytest.approx(0.0)


def test_compare_flags_sign_flip() -> None:
    base = {
        "feature": ["a", "b"],
        "auc": [1.0, 0.0],
        "rank_biserial": [1.0, -1.0],
        "spearman": [0.8, -0.8],
        "coverage": [1.0, 1.0],
        "missing_benign": [0.0, 0.0],
        "missing_malicious": [0.0, 0.0],
    }
    left = pd.DataFrame(base)
    right = pd.DataFrame(base)
    right["rank_biserial"] = [-1.0, 1.0]
    right["auc"] = [0.0, 1.0]
    right["spearman"] = [-0.8, 0.8]

    comparison = compare_feature_label_stats({"2017": left, "unsw": right}).set_index(
        "feature"
    )

    assert comparison.loc["a", "delta_unsw_2017"] == pytest.approx(-2.0)
    assert bool(comparison.loc["a", "sign_flip_2017_unsw"]) is True
    assert bool(comparison.loc["b", "sign_flip_2017_unsw"]) is True


def test_compare_three_datasets_adds_all_pairwise_columns() -> None:
    base = {
        "feature": ["a"],
        "auc": [1.0],
        "rank_biserial": [1.0],
        "spearman": [0.8],
        "coverage": [1.0],
        "missing_benign": [0.0],
        "missing_malicious": [0.0],
    }
    stats = {
        "2017": pd.DataFrame(base),
        "unsw": pd.DataFrame(base),
        "2018": pd.DataFrame(base),
    }
    stats["unsw"]["rank_biserial"] = [-1.0]
    stats["2018"]["rank_biserial"] = [0.5]

    comparison = compare_feature_label_stats(stats)

    for column in (
        "delta_unsw_2017",
        "delta_2018_2017",
        "delta_2018_unsw",
        "sign_flip_2017_unsw",
        "sign_flip_2017_2018",
        "sign_flip_unsw_2018",
    ):
        assert column in comparison.columns


def test_report_includes_three_dataset_sections(tmp_path: Path) -> None:
    base = {
        "feature": ["a", "b"],
        "auc": [1.0, 0.0],
        "rank_biserial": [1.0, -1.0],
        "spearman": [0.8, -0.8],
        "coverage": [1.0, 1.0],
        "missing_benign": [0.0, 0.0],
        "missing_malicious": [0.0, 0.0],
    }
    stats = {"2017": pd.DataFrame(base)}
    stats["unsw"] = pd.DataFrame(base)
    stats["unsw"]["rank_biserial"] = [0.5, 1.0]
    stats["unsw"]["auc"] = [0.75, 1.0]
    stats["unsw"]["spearman"] = [0.5, 0.8]
    stats["2018"] = pd.DataFrame(base)
    stats["2018"]["rank_biserial"] = [0.5, -0.5]
    stats["2018"]["auc"] = [0.75, 0.25]
    stats["2018"]["spearman"] = [0.5, -0.5]

    comparison = compare_feature_label_stats(stats)
    infos = [
        DatasetInfo("2017", "CIC-IDS2017", 100, 17),
        DatasetInfo("unsw", "CIC-UNSW-NB15", 100, 4),
        DatasetInfo("2018", "CSE-CIC-IDS2018", 100, 6),
    ]
    report = tmp_path / "report.md"
    write_markdown_report(comparison, infos, report)

    text = report.read_text(encoding="utf-8")
    assert "Largest sign flips: 2017 vs UNSW" in text
    assert "Largest changes: 2017 vs 2018" in text
    assert "Largest sign flips: UNSW vs 2018" in text
    assert "Most stable associations" in text


def test_dataset_info() -> None:
    frame = pd.DataFrame({"binary_label": [0, 0, 1, 1, 1]})
    info = dataset_info("2017", "CIC-IDS2017", frame)
    assert info.rows == 5
    assert info.attacks == 3
    assert info.prevalence == pytest.approx(0.6)


def test_canonical_attack_type() -> None:
    cases = {
        "BENIGN": "Benign",
        "DoS Hulk": "DoS",
        "DoS Slowloris - Attempted": "DoS",
        "DDoS-HOIC": "DDoS",
        "FTP-Patator": "Brute Force",
        "SSH-BruteForce": "Brute Force",
        "Web Attack - Brute Force - Attempted": "Web Attack",
        "Infiltration - NMAP Portscan": "Portscan",
        "Infiltration - Dropbox Download": "Infiltration",
        "Botnet Ares": "Botnet",
        "Exploits": "Exploits",
        "Reconnaissance": "Reconnaissance",
    }
    for raw, expected in cases.items():
        assert canonical_attack_type(raw) == expected


def test_attack_type_stats_are_per_family() -> None:
    n_benign, n_dos, n_fuzz = 200, 60, 60
    frame = pd.DataFrame(
        {
            "dataset": ["test"] * (n_benign + n_dos + n_fuzz),
            "binary_label": [0] * n_benign + [1] * (n_dos + n_fuzz),
            "original_label": ["Benign"] * n_benign
            + ["DoS Hulk"] * n_dos
            + ["Fuzzers"] * n_fuzz,
            "high_for_dos": [0.0] * n_benign + [1.0] * n_dos + [0.0] * n_fuzz,
            "low_for_fuzzers": [1.0] * n_benign + [1.0] * n_dos + [0.0] * n_fuzz,
        }
    )
    result = attack_type_stats(
        frame,
        features=["high_for_dos", "low_for_fuzzers"],
        min_attacks=50,
        min_benign=50,
        max_benign=1000,
        max_attacks_per_type=1000,
    )
    stats = result.stats.set_index(["attack_type", "feature"])

    assert set(result.counts.loc[result.counts["included"], "attack_type"]) == {
        "DoS",
        "Fuzzers",
    }
    assert stats.loc[("DoS", "high_for_dos"), "rank_biserial"] == pytest.approx(1.0)
    assert stats.loc[("Fuzzers", "low_for_fuzzers"), "rank_biserial"] == pytest.approx(
        -1.0
    )
    assert stats.loc[("DoS", "high_for_dos"), "n_attack"] == n_dos
