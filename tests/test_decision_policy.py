"""Tests for the decision-policy benchmark."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.flowclassifier.decision_policy import (
    RULE_GLOBAL,
    RULE_SEGMENT_EQUAL,
    RULE_SEGMENT_ORACLE,
    RULE_TRANSPORTED,
    RULE_TRANSPORTED_CALIBRATED,
    benchmark,
    evaluate_decision,
    global_rule,
    oracle_allocation_rule,
    parse_flow_tuple,
    per_segment_rule,
    segment_by_port,
    segment_by_port_class,
    segment_by_protocol,
    segment_by_size,
    segment_report,
    threshold_at_fpr,
)


def test_parse_flow_tuple_splits_ports_and_protocol() -> None:
    frame = parse_flow_tuple(
        pd.Series(
            [
                "59.166.0.1-149.171.126.4-41773-53-17",
                "192.168.10.1-192.168.10.50-50201-80-6",
                "not-a-flow-id",
            ]
        )
    )
    assert frame["dst_port"].iloc[0] == 53
    assert frame["src_port"].iloc[0] == 41773
    assert frame["protocol_number"].iloc[0] == 17
    assert frame["dst_port"].iloc[1] == 80
    assert np.isnan(frame["dst_port"].iloc[2])


def test_segment_by_port_keeps_top_k_and_labels_the_rest() -> None:
    ports = pd.Series([80] * 50 + [443] * 30 + [22] * 5 + [5000] * 2 + [np.nan])
    labels = segment_by_port(ports, top_k=2)

    assert set(labels) == {"port_80", "port_443", "other", "unparsed"}
    assert (labels == "port_80").sum() == 50
    assert (labels == "other").sum() == 7
    assert (labels == "unparsed").sum() == 1


def test_segment_by_port_class_and_protocol() -> None:
    classes = segment_by_port_class(pd.Series([80, 443, 8080, 50000, np.nan]))
    assert classes.tolist() == [
        "well_known",
        "well_known",
        "registered",
        "ephemeral",
        "unparsed",
    ]

    protocols = segment_by_protocol(pd.Series([6, 17, 1, np.nan]))
    assert protocols.tolist() == ["tcp", "udp", "other", "unparsed"]


def test_segment_by_size_produces_deciles() -> None:
    labels = segment_by_size(np.arange(100, dtype=np.float64), bins=10)
    assert labels[0] == "size_0"
    assert labels[-1] == "size_9"
    assert len(np.unique(labels)) == 10


def test_threshold_at_fpr_stays_within_budget() -> None:
    scores = np.arange(1000, dtype=np.float64)
    labels = np.zeros(1000, dtype=np.int8)

    threshold = threshold_at_fpr(scores, labels, 0.01)
    achieved = float((scores >= threshold).mean())

    assert achieved <= 0.01 + 1e-12
    assert achieved > 0.0


def test_threshold_at_fpr_refuses_to_alarm_when_budget_is_below_one_flow() -> None:
    scores = np.arange(100, dtype=np.float64)
    labels = np.zeros(100, dtype=np.int8)

    threshold = threshold_at_fpr(scores, labels, 0.001)

    assert (scores >= threshold).sum() == 0


def test_threshold_without_benign_reference_never_alarms() -> None:
    scores = np.arange(10, dtype=np.float64)
    labels = np.ones(10, dtype=np.int8)

    threshold = threshold_at_fpr(scores, labels, 0.01)

    assert threshold == float("inf")


def test_evaluate_decision_computes_rates() -> None:
    labels = np.array([1, 1, 1, 1, 0, 0, 0, 0])
    predicted = np.array([1, 1, 0, 0, 1, 0, 0, 0])

    metrics = evaluate_decision(labels, predicted)

    assert metrics["tp"] == 2
    assert metrics["fn"] == 2
    assert metrics["fp"] == 1
    assert metrics["tn"] == 3
    assert metrics["recall"] == pytest.approx(0.5)
    assert metrics["precision"] == pytest.approx(2 / 3, rel=1e-6)
    assert metrics["fpr"] == pytest.approx(0.25)


def _reallocation_frame() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A benign-heavy, attack-free segment dominates the global budget.

    ``port_443`` holds 10,000 benign flows with high scores and no attacks.
    ``port_80`` holds 1,000 benign flows with low scores and 2,000 attacks with
    mid-range scores. A single global threshold is forced above every attack by
    the quiet-but-high-scoring benign mass, so it cannot detect anything unless
    the budget is reallocated away from ``port_443``.
    """
    rng = np.random.default_rng(7)
    benign_high = rng.uniform(0.5, 0.95, 10_000)
    benign_low = rng.uniform(0.0, 0.3, 1_000)
    attacks = rng.uniform(0.6, 0.9, 2_000)

    scores = np.concatenate([benign_high, benign_low, attacks])
    labels = np.concatenate(
        [
            np.zeros(benign_high.size, dtype=np.int8),
            np.zeros(benign_low.size, dtype=np.int8),
            np.ones(attacks.size, dtype=np.int8),
        ]
    )
    segments = np.concatenate(
        [
            np.full(benign_high.size, "port_443", dtype=object),
            np.full(benign_low.size, "port_80", dtype=object),
            np.full(attacks.size, "port_80", dtype=object),
        ]
    )
    return scores, labels, segments


def test_global_threshold_loses_to_reallocation() -> None:
    scores, labels, segments = _reallocation_frame()

    global_metrics = evaluate_decision(
        labels, global_rule(scores, labels, 0.01)["predicted"]
    )
    equal_metrics = evaluate_decision(
        labels, per_segment_rule(scores, labels, segments, 0.01)["predicted"]
    )
    oracle_metrics = evaluate_decision(
        labels, oracle_allocation_rule(scores, labels, segments, 0.01)["predicted"]
    )

    assert global_metrics["recall"] < 0.1
    assert equal_metrics["recall"] > 0.9
    assert oracle_metrics["recall"] > 0.9

    for metrics in (global_metrics, equal_metrics, oracle_metrics):
        assert metrics["fpr"] <= 0.01 + 1e-9


def test_oracle_gives_no_budget_to_attack_free_segments() -> None:
    scores, labels, segments = _reallocation_frame()

    result = oracle_allocation_rule(scores, labels, segments, 0.01)

    assert result["allocation"]["port_443"]["attacks"] == 0
    assert result["allocation"]["port_443"]["fp_allowance"] == pytest.approx(0.0)
    assert result["thresholds"]["port_443"] == float("inf")
    assert not result["predicted"][segments == "port_443"].any()


def test_benchmark_reports_every_rule_including_transported() -> None:
    scores, labels, segments = _reallocation_frame()

    payload = benchmark(
        scores,
        labels,
        segments,
        budgets=(0.01,),
        transported_thresholds={0.01: 0.9},
    )
    entry = payload["budgets"]["0.01"]

    assert set(entry["rules"]) == {
        RULE_GLOBAL,
        RULE_SEGMENT_EQUAL,
        RULE_SEGMENT_ORACLE,
        RULE_TRANSPORTED,
    }
    assert entry["rules"][RULE_TRANSPORTED]["threshold"] == pytest.approx(0.9)
    assert payload["attacks"] == 2_000
    assert 0.5 < payload["ranking"]["roc_auc"] <= 1.0


def test_segment_report_accounts_for_the_global_budget() -> None:
    scores, labels, segments = _reallocation_frame()

    rows = segment_report(scores, labels, segments, 0.01)
    by_segment = {row["segment"]: row for row in rows}

    assert by_segment["port_443"]["attacks"] == 0
    assert by_segment["port_443"]["global_fp_share"] > 0.9
    assert by_segment["port_80"]["attacks"] == 2_000
    assert by_segment["port_80"]["benign"] == 1_000


def _stub_payload(fold: str) -> dict:
    """A payload shaped like ``run_fold``'s output, without touching the data."""
    from scripts.diagnose_decision_policy import build_report  # noqa: F401

    scores, labels, segments = _reallocation_frame()
    base = benchmark(
        scores, labels, segments, budgets=(0.01,), transported_thresholds={0.01: 0.9}
    )
    base["budgets"]["0.01"]["rules"][RULE_TRANSPORTED_CALIBRATED] = base["budgets"][
        "0.01"
    ]["rules"][RULE_TRANSPORTED]
    equal = base["budgets"]["0.01"]["rules"][RULE_SEGMENT_EQUAL]
    oracle = base["budgets"]["0.01"]["rules"][RULE_SEGMENT_ORACLE]
    base.update(
        {
            "fold": fold,
            "source": "src",
            "target": "tgt",
            "protocol": {
                "trees": 10,
                "rf_rows": 1_000,
                "val_frac": 0.2,
                "seed": 42,
                "budgets": [0.01],
                "top_ports": 8,
                "target_rows": len(labels),
                "target_attacks": int(labels.sum()),
                "source_rows": 12_000,
                "source_duplicate_rows": 10,
                "target_duplicate_rows": 0,
                "target_cross_dataset_removed": 0,
            },
            "segmenters": {
                "port": {"0.01": {"segments": 2, RULE_SEGMENT_EQUAL: equal, RULE_SEGMENT_ORACLE: oracle}}
            },
        }
    )
    return base


def test_build_report_renders_every_section() -> None:
    from scripts.diagnose_decision_policy import build_report

    report = build_report([_stub_payload("2018-to-2017"), _stub_payload("unsw-to-2017")])

    assert report.startswith("# Decision-policy benchmark")
    assert "## Recall at a 1.0% benign budget (primary)" in report
    assert "## Where the global budget goes" in report
    assert "## Segmenter sensitivity" in report
    assert "## Key findings" in report
    assert "`2018-to-2017`" in report
    assert "—" not in report.split("## Key findings")[0].split("transported")[0]

