"""Decision-policy benchmark for cross-dataset flow scoring.

A detector's operating point has two halves: the *score* (how well flows are
ranked) and the *decision rule* (which scores become alarms). The repository
measures the second half with a single global threshold transported from the
source environment. That rule is a special case, and a pessimistic one: it
spends the whole false-positive budget on whichever population produces the
most benign alarms, even when a different population holds most of the attacks.

This module holds the label-free scoring arithmetic only. It takes scores that
were computed elsewhere and compares decision rules over exactly the same
scores, so any difference between rows is attributable to the rule:

``transported``
    One threshold fitted on source validation benign flows and applied
    unchanged. This is the protocol the repository reports today.

``global``
    One threshold fitted on target benign flows at the budget. This is the best
    any *single-threshold* rule can do locally, and it removes threshold
    transport from the comparison.

``segment_equal``
    One threshold per segment, each at the same FPR budget. Deployable: it needs
    a local benign baseline per segment, but no labels.

``segment_oracle``
    The global budget is allocated across segments in proportion to each
    segment's attack mass. Uses target labels, so it is an upper bound on what
    reallocation can buy, never a deployable result.

Segmenters are all label-free (destination port, port class, protocol, flow
size), so the only place target labels enter is the oracle allocation.

Important property: a per-segment rule is *not* a point on the global ROC curve.
Reallocating the budget across segments breaks global monotonicity in the score,
which is why reallocation can recover recall at a fixed FPR that no single
threshold can reach. Reporting "recall at 1% target FPR" from a single threshold
therefore understates what a conditional rule achieves.
"""
from __future__ import annotations

from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

RULE_TRANSPORTED = "transported"
RULE_TRANSPORTED_CALIBRATED = "transported_calibrated"
RULE_GLOBAL = "global"
RULE_SEGMENT_EQUAL = "segment_equal"
RULE_SEGMENT_ORACLE = "segment_oracle"

DEFAULT_TOP_PORTS = 8


# --------------------------------------------------------------------------- #
# Flow-tuple parsing and label-free segmenters
# --------------------------------------------------------------------------- #
def parse_flow_tuple(flow_ids: pd.Series) -> pd.DataFrame:
    """Split CICFlowMeter ``Flow ID`` strings into ports and protocol.

    The format is ``srcIP-src-dstIP-dst-srcPort-dstPort-protocol``; IPs contain
    dots, not hyphens, so a five-way split is unambiguous. Unparseable rows get
    ``NaN`` and are reported as their own segment rather than dropped.
    """
    parts = flow_ids.astype(str).str.split("-")
    frame = pd.DataFrame(index=flow_ids.index)
    frame["src_port"] = pd.to_numeric(parts.str[2], errors="coerce")
    frame["dst_port"] = pd.to_numeric(parts.str[3], errors="coerce")
    frame["protocol_number"] = pd.to_numeric(parts.str[4], errors="coerce")
    return frame


def segment_by_port(
    dst_port: pd.Series,
    *,
    top_k: int = DEFAULT_TOP_PORTS,
) -> np.ndarray:
    """Group destination ports into the ``top_k`` most frequent plus ``other``.

    The top ports are chosen by frequency on the frame being segmented, which
    uses no labels. A deployment would freeze the list from a benign baseline.
    Unparseable rows form their own ``unparsed`` segment.
    """
    if top_k < 1:
        raise ValueError("top_k must be positive")
    values = pd.to_numeric(pd.Series(dst_port), errors="coerce").to_numpy(dtype=np.float64)
    finite = np.isfinite(values)
    ports = np.where(finite, np.rint(values), -1).astype(np.int64)

    labels = np.full(ports.size, "other", dtype=object)
    if finite.any():
        unique, counts = np.unique(ports[finite], return_counts=True)
        order = np.argsort(-counts, kind="stable")[:top_k]
        top = unique[order]
        is_top = np.isin(ports, top)
        labels[is_top] = np.char.add("port_", ports[is_top].astype(str))
    labels[~finite] = "unparsed"
    return labels


def segment_by_port_class(dst_port: pd.Series) -> np.ndarray:
    """Well-known / registered / ephemeral / unparsed destination port."""
    ports = pd.to_numeric(pd.Series(dst_port), errors="coerce").to_numpy()
    labels = np.full(len(ports), "unparsed", dtype=object)
    valid = np.isfinite(ports)
    labels[valid & (ports >= 0) & (ports <= 1023)] = "well_known"
    labels[valid & (ports > 1023) & (ports <= 49151)] = "registered"
    labels[valid & (ports > 49151) & (ports <= 65535)] = "ephemeral"
    return labels


def segment_by_protocol(protocol_number: pd.Series) -> np.ndarray:
    """Transport protocol number as the segment (6 TCP, 17 UDP, other)."""
    values = pd.to_numeric(pd.Series(protocol_number), errors="coerce").to_numpy()
    labels = np.full(len(values), "other", dtype=object)
    labels[values == 6] = "tcp"
    labels[values == 17] = "udp"
    labels[~np.isfinite(values)] = "unparsed"
    return labels


def segment_by_size(
    total_bytes: np.ndarray | pd.Series,
    *,
    bins: int = 10,
) -> np.ndarray:
    """Quantile buckets of flow size, a segmenter that needs no header data.

    Size deciles are computed on the frame being segmented (labels unused). They
    are the fallback segmenter for encrypted or header-stripped traffic where
    ports are unavailable.
    """
    if bins < 2:
        raise ValueError("bins must be at least 2")
    values = np.asarray(total_bytes, dtype=np.float64)
    labels = np.full(len(values), "unparsed", dtype=object)
    finite = np.isfinite(values)
    if finite.sum() == 0:
        return labels
    edges = np.quantile(values[finite], np.linspace(0.0, 1.0, bins + 1)[1:-1])
    bucket = np.searchsorted(edges, values[finite], side="right")
    labels[finite] = np.char.add("size_", bucket.astype(str))
    return labels


# --------------------------------------------------------------------------- #
# Threshold arithmetic
# --------------------------------------------------------------------------- #
def threshold_at_fpr(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    budget: float,
) -> float:
    """Lowest threshold whose benign alarm rate does not exceed ``budget``.

    This returns a realisable operating point rather than an interpolated
    quantile: the candidate thresholds are the distinct score values, and the
    reported value is the lowest one whose cumulative benign alarm rate stays
    within budget. Because every flow sharing the cutoff value is included, the
    achieved FPR is at most ``budget`` and is usually strictly below it when the
    score distribution is coarse (isotonic atoms, shallow forests). That gap is
    the decision cliff, so callers should report the achieved FPR rather than
    the requested budget.

    Returning the *lowest* feasible threshold maximises recall subject to the
    budget, which makes rules comparable: each rule is given the best operating
    point it can reach at that budget.
    """
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels)
    if not 0.0 < budget <= 1.0:
        raise ValueError("budget must be in (0, 1]")
    if not np.all(np.isfinite(scores)):
        raise ValueError("scores must be finite")
    benign = labels == 0
    total_benign = int(benign.sum())
    if total_benign == 0:
        # No benign reference: refuse to alarm rather than guess.
        return float("inf")

    distinct = np.unique(scores)
    position = np.searchsorted(distinct, scores)
    benign_per_value = np.bincount(position[benign], minlength=distinct.size)
    at_or_above = np.cumsum(benign_per_value[::-1])[::-1]

    feasible = at_or_above <= budget * total_benign + 1e-9
    if not feasible.any():
        # Even the highest score alarms more benign flows than the budget allows.
        return float("inf")
    index = int(np.argmax(feasible))
    return float(distinct[index])


def evaluate_decision(
    labels: np.ndarray | Sequence[int],
    predicted: np.ndarray | Sequence[bool],
) -> dict[str, Any]:
    """Confusion counts and rate metrics for one decision rule."""
    labels = np.asarray(labels).astype(np.int8)
    predicted = np.asarray(predicted).astype(bool)
    if labels.shape != predicted.shape:
        raise ValueError("labels and predicted must have the same shape")
    tp = int((predicted & (labels == 1)).sum())
    fp = int((predicted & (labels == 0)).sum())
    fn = int((~predicted & (labels == 1)).sum())
    tn = int((~predicted & (labels == 0)).sum())
    positives, negatives = tp + fn, fp + tn
    precision = tp / max(tp + fp, 1)
    recall = tp / max(positives, 1)
    return {
        "rows": int(labels.size),
        "positives": int(positives),
        "negatives": int(negatives),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(float(precision), 6),
        "recall": round(float(recall), 6),
        "f1": round(float(2 * precision * recall / max(precision + recall, 1e-12)), 6),
        "fpr": round(float(fp / max(negatives, 1)), 6),
        "alarm_rate": round(float(predicted.mean()) if predicted.size else 0.0, 6),
    }


# --------------------------------------------------------------------------- #
# Decision rules
# --------------------------------------------------------------------------- #
def apply_threshold(scores: np.ndarray | Sequence[float], threshold: float) -> np.ndarray:
    return np.asarray(scores, dtype=np.float64) >= float(threshold)


def global_rule(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    budget: float,
) -> dict[str, Any]:
    """One threshold for every flow, fitted on the frame's benign flows."""
    threshold = threshold_at_fpr(scores, labels, budget)
    predicted = apply_threshold(scores, threshold)
    return {"threshold": threshold, "predicted": predicted}


def per_segment_rule(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    segments: np.ndarray | Sequence[str],
    budget: float,
) -> dict[str, Any]:
    """One threshold per segment, each segment held to the same FPR budget."""
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels)
    segments = np.asarray(segments).astype(str)
    if not (len(scores) == len(labels) == len(segments)):
        raise ValueError("scores, labels and segments must have the same length")
    predicted = np.zeros(len(scores), dtype=bool)
    thresholds: dict[str, float] = {}
    for name in np.unique(segments):
        mask = segments == name
        threshold = threshold_at_fpr(scores[mask], labels[mask], budget)
        thresholds[str(name)] = threshold
        predicted[mask] = scores[mask] >= threshold
    return {"thresholds": thresholds, "predicted": predicted}


def oracle_allocation_rule(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    segments: np.ndarray | Sequence[str],
    budget: float,
) -> dict[str, Any]:
    """Allocate the global FP budget across segments by attack mass.

    Uses the target labels to decide how much budget each segment receives, so
    the result is an upper bound on reallocation: a real deployment must supply
    the allocation from a prior, a cost model, or an operator policy.
    """
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels).astype(np.int8)
    segments = np.asarray(segments).astype(str)
    if not (len(scores) == len(labels) == len(segments)):
        raise ValueError("scores, labels and segments must have the same length")
    total_allowance = budget * float((labels == 0).sum())
    total_attacks = max(int(labels.sum()), 1)

    predicted = np.zeros(len(scores), dtype=bool)
    thresholds: dict[str, float] = {}
    allocation: dict[str, dict[str, float]] = {}
    for name in np.unique(segments):
        mask = segments == name
        segment_labels = labels[mask]
        segment_attacks = int(segment_labels.sum())
        segment_benign = int((segment_labels == 0).sum())
        share = segment_attacks / total_attacks
        allowance = total_allowance * share
        local_budget = allowance / segment_benign if segment_benign else 0.0
        local_budget = min(max(local_budget, 0.0), 1.0)
        threshold = (
            threshold_at_fpr(scores[mask], segment_labels, local_budget)
            if local_budget > 0
            else float("inf")
        )
        thresholds[str(name)] = threshold
        allocation[str(name)] = {
            "attack_share": round(float(share), 6),
            "fp_allowance": round(float(allowance), 1),
            "local_budget": round(float(local_budget), 6),
            "benign": segment_benign,
            "attacks": segment_attacks,
        }
        if np.isfinite(threshold):
            predicted[mask] = scores[mask] >= threshold
    return {"thresholds": thresholds, "predicted": predicted, "allocation": allocation}


# --------------------------------------------------------------------------- #
# Benchmark driver
# --------------------------------------------------------------------------- #
def segment_report(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    segments: np.ndarray | Sequence[str],
    budget: float,
) -> list[dict[str, Any]]:
    """Per-segment view of why the global rule spends its budget where it does."""
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels).astype(np.int8)
    segments = np.asarray(segments).astype(str)
    global_pred = global_rule(scores, labels, budget)["predicted"]

    total_attacks = max(int(labels.sum()), 1)
    total_benign = max(int((labels == 0).sum()), 1)
    total_fp = max(int(global_pred[labels == 0].sum()), 1)

    rows: list[dict[str, Any]] = []
    for name in np.unique(segments):
        mask = segments == name
        segment_labels = labels[mask]
        attacks = int(segment_labels.sum())
        benign = int((segment_labels == 0).sum())
        fp = int(global_pred[mask & (labels == 0)].sum())
        predicted_attacks = int(global_pred[mask & (labels == 1)].sum())
        rows.append(
            {
                "segment": str(name),
                "rows": int(mask.sum()),
                "attacks": attacks,
                "benign": benign,
                "attack_share": round(float(attacks / total_attacks), 6),
                "benign_share": round(float(benign / total_benign), 6),
                "global_fp": fp,
                "global_fp_share": round(float(fp / total_fp), 6),
                "global_recall": round(float(predicted_attacks / max(attacks, 1)), 6),
                "attack_density": round(float(attacks / max(int(mask.sum()), 1)), 6),
                "mean_score_attack": (
                    round(float(scores[mask & (labels == 1)].mean()), 6) if attacks else None
                ),
                "mean_score_benign": (
                    round(float(scores[mask & (labels == 0)].mean()), 6) if benign else None
                ),
            }
        )
    rows.sort(key=lambda row: row["attacks"], reverse=True)
    return rows


def benchmark(
    scores: np.ndarray | Sequence[float],
    labels: np.ndarray | Sequence[int],
    segments: np.ndarray | Sequence[str],
    *,
    budgets: Iterable[float] = (0.001, 0.01, 0.05),
    transported_thresholds: dict[float, float] | None = None,
    compute_segment_detail: bool = True,
) -> dict[str, Any]:
    """Compare decision rules on one set of scores.

    ``transported_thresholds`` maps a budget to a threshold fitted on source
    validation benign flows; it is scored unchanged on this frame, exactly as the
    repository's LODO protocol does.
    """
    from sklearn.metrics import average_precision_score, roc_auc_score

    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels).astype(np.int8)
    segments = np.asarray(segments).astype(str)
    if not (len(scores) == len(labels) == len(segments)):
        raise ValueError("scores, labels and segments must have the same length")

    payload: dict[str, Any] = {
        "rows": int(labels.size),
        "attacks": int(labels.sum()),
        "ranking": {},
        "budgets": {},
    }
    if 0 < int(labels.sum()) < labels.size:
        payload["ranking"] = {
            "roc_auc": round(float(roc_auc_score(labels, scores)), 6),
            "pr_auc": round(float(average_precision_score(labels, scores)), 6),
        }

    for budget in budgets:
        entry: dict[str, Any] = {"budget": float(budget), "rules": {}}

        global_result = global_rule(scores, labels, budget)
        entry["rules"][RULE_GLOBAL] = {
            "threshold": global_result["threshold"],
            **evaluate_decision(labels, global_result["predicted"]),
        }

        equal_result = per_segment_rule(scores, labels, segments, budget)
        entry["rules"][RULE_SEGMENT_EQUAL] = {
            "segments": int(len(equal_result["thresholds"])),
            **evaluate_decision(labels, equal_result["predicted"]),
        }

        oracle_result = oracle_allocation_rule(scores, labels, segments, budget)
        entry["rules"][RULE_SEGMENT_ORACLE] = {
            "allocation": oracle_result["allocation"],
            **evaluate_decision(labels, oracle_result["predicted"]),
        }

        if transported_thresholds and budget in transported_thresholds:
            threshold = float(transported_thresholds[budget])
            entry["rules"][RULE_TRANSPORTED] = {
                "threshold": threshold,
                **evaluate_decision(labels, apply_threshold(scores, threshold)),
            }

        if compute_segment_detail:
            entry["segments"] = segment_report(scores, labels, segments, budget)
        payload["budgets"][f"{budget:g}"] = entry
    return payload
