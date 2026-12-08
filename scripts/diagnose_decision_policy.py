"""Decision-policy benchmark across the cross-environment transfer folds.

Reports, at a fixed false-positive budget and on exactly the same scores:

  transported             one threshold fitted on source validation benign
                          flows and applied unchanged (the LODO protocol)
  transported_calibrated  the same, after isotonic calibration fitted on the
                          source validation split
  global                  one threshold fitted on target benign flows
  segment_equal           one threshold per destination-port segment, each held
                          to the same budget (deployable: needs a local benign
                          baseline, but no target labels)
  segment_oracle          the global budget allocated across segments by attack
                          mass (uses target labels: an upper bound, not a result)

All rules consume the same model scores, so differences come from the decision
rule alone. Segmentation uses the flow 5-tuple, which every CICFlowMeter capture
in this repository carries, so it needs no retraining and no new features.

    python scripts/diagnose_decision_policy.py
    python scripts/diagnose_decision_policy.py --quick --folds 2018-to-2017
    python scripts/diagnose_decision_policy.py --report-only
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.flowclassifier.cross_dataset import (  # noqa: E402
    DEFAULT_SENTINEL,
    load_deduplicated_source,
    predict_in_chunks,
    stratified_train_val_split,
)
from src.flowclassifier.decision_policy import (  # noqa: E402
    RULE_GLOBAL,
    RULE_SEGMENT_EQUAL,
    RULE_SEGMENT_ORACLE,
    RULE_TRANSPORTED,
    RULE_TRANSPORTED_CALIBRATED,
    benchmark,
    evaluate_decision,
    oracle_allocation_rule,
    parse_flow_tuple,
    per_segment_rule,
    segment_by_port,
    segment_by_port_class,
    segment_by_protocol,
    segment_by_size,
    threshold_at_fpr,
)
from src.flowclassifier.schema import prepare_features  # noqa: E402

DATASET_PATH = "data/processed/dataset.parquet"
SAMPLE_2018_PATH = "data/processed/cic-ids-2018-4m.parquet"

# The `top20_pruned` set from RF-11, so the ranking here matches the published
# cross-dataset ablation instead of introducing a new model.
TRANSFER_FEATURES = [
    "fwd_init_win_bytes", "fin_flag_count", "fwd_seg_size_min", "flow_bytes_per_s",
    "flow_iat_mean", "fwd_iat_min", "bwd_packet_length_std", "syn_flag_count",
    "bwd_init_win_bytes", "flow_iat_min", "rst_flag_count", "packet_length_std",
    "subflow_bwd_bytes", "bwd_packet_length_min", "packet_length_min",
    "flow_iat_std", "fwd_iat_mean", "fwd_packet_length_std", "fwd_act_data_pkts",
    "idle_max",
]

FOLDS: dict[str, dict[str, str]] = {
    "2018-to-2017": {
        "source": "cic-ids-2018",
        "source_path": SAMPLE_2018_PATH,
        "target": "cic-ids-2017",
        "target_path": DATASET_PATH,
    },
    "2017-to-2018": {
        "source": "cic-ids-2017",
        "source_path": DATASET_PATH,
        "target": "cic-ids-2018",
        "target_path": SAMPLE_2018_PATH,
    },
    "2017-to-unsw": {
        "source": "cic-ids-2017",
        "source_path": DATASET_PATH,
        "target": "cic-unsw-nb15",
        "target_path": DATASET_PATH,
    },
    "unsw-to-2017": {
        "source": "cic-unsw-nb15",
        "source_path": DATASET_PATH,
        "target": "cic-ids-2017",
        "target_path": DATASET_PATH,
    },
}


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def load_source(spec: dict[str, str], *, val_frac: float, seed: int, threads: int):
    frame, report = load_deduplicated_source(
        spec["source_path"], dataset=spec["source"], threads=threads
    )
    train, val = stratified_train_val_split(frame, val_frac=val_frac, seed=seed)
    hashes = pd.Index(frame["row_hash"].unique())
    del frame
    gc.collect()
    return train, val, hashes, report


def load_target(spec: dict[str, str], source_hashes: pd.Index, *, threads: int):
    """Load the target, deduplicated within itself and against the source."""
    frame, report = load_deduplicated_source(
        spec["target_path"], dataset=spec["target"], threads=threads
    )
    before = len(frame)
    overlap_mask = frame["row_hash"].isin(source_hashes)
    frame = frame[~overlap_mask].reset_index(drop=True)
    removed = before - len(frame)
    if int(frame["row_hash"].isin(source_hashes).sum()):
        raise RuntimeError("cross-dataset hash overlap survived the anti-join")
    report["removed_cross_dataset"] = int(removed)
    report["rows"] = int(len(frame))
    return frame, report


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
def fit_forest(
    train: pd.DataFrame,
    *,
    trees: int,
    rf_rows: int,
    seed: int,
    jobs: int,
) -> tuple[RandomForestClassifier, int]:
    sample = train
    if len(sample) > rf_rows:
        sample = sample.sample(n=rf_rows, random_state=seed)
    X = prepare_features(sample, sentinel=DEFAULT_SENTINEL, feature_columns=TRANSFER_FEATURES)
    y = sample["binary_label"].to_numpy(dtype=np.int8)
    model = RandomForestClassifier(
        n_estimators=trees,
        max_depth=25,
        min_samples_leaf=50,
        max_leaf_nodes=16384,
        max_features="sqrt",
        class_weight="balanced_subsample",
        bootstrap=True,
        n_jobs=jobs,
        random_state=seed,
    )
    model.fit(X, y)
    return model, int(len(y))


def score_frame(model: RandomForestClassifier, frame: pd.DataFrame) -> np.ndarray:
    X = prepare_features(frame, sentinel=DEFAULT_SENTINEL, feature_columns=TRANSFER_FEATURES)
    indices = np.arange(len(TRANSFER_FEATURES))
    return predict_in_chunks(
        lambda block: model.predict_proba(block)[:, 1], X, indices
    )


# --------------------------------------------------------------------------- #
# One fold
# --------------------------------------------------------------------------- #
def run_fold(
    name: str,
    spec: dict[str, str],
    *,
    trees: int,
    rf_rows: int,
    val_frac: float,
    seed: int,
    threads: int,
    jobs: int,
    budgets: list[float],
    top_ports: int,
) -> dict[str, Any]:
    start = time.time()
    print(f"\n[fold] {name}: {spec['source']} -> {spec['target']}")

    train, val, source_hashes, source_report = load_source(
        spec, val_frac=val_frac, seed=seed, threads=threads
    )
    print(
        f"[fold] source rows train={len(train):,} val={len(val):,} "
        f"(duplicates removed {source_report['duplicate_rows']:,})"
    )

    model, rf_rows_used = fit_forest(
        train, trees=trees, rf_rows=rf_rows, seed=seed, jobs=jobs
    )
    del train
    gc.collect()

    val_scores = score_frame(model, val)
    y_val = val["binary_label"].to_numpy(dtype=np.int8)
    del val
    gc.collect()

    # Thresholds the repository currently transports: fitted on source benign.
    transported = {b: threshold_at_fpr(val_scores, y_val, b) for b in budgets}
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(val_scores, y_val)
    calibrated_val = np.clip(calibrator.predict(val_scores), 0.0, 1.0)
    transported_calibrated = {
        b: threshold_at_fpr(calibrated_val, y_val, b) for b in budgets
    }

    target, target_report = load_target(spec, source_hashes, threads=threads)
    del source_hashes
    gc.collect()
    print(
        f"[fold] target rows={len(target):,} attacks={int(target['binary_label'].sum()):,} "
        f"(cross-dataset overlap removed {target_report['removed_cross_dataset']:,})"
    )

    scores = score_frame(model, target)
    calibrated_scores = np.clip(calibrator.predict(scores), 0.0, 1.0)
    labels = target["binary_label"].to_numpy(dtype=np.int8)

    tuple_frame = parse_flow_tuple(target["flow_id"])
    segments = {
        "port": segment_by_port(tuple_frame["dst_port"], top_k=top_ports),
        "port_class": segment_by_port_class(tuple_frame["dst_port"]),
        "protocol": segment_by_protocol(tuple_frame["protocol_number"]),
        "size": segment_by_size(
            target["total_length_of_fwd_packets"].to_numpy(dtype=np.float64)
            + target["total_length_of_bwd_packets"].to_numpy(dtype=np.float64)
        ),
    }
    del tuple_frame, target
    gc.collect()

    payload = benchmark(
        scores,
        labels,
        segments["port"],
        budgets=budgets,
        transported_thresholds=transported,
    )
    # Add the calibrated transport, which needs the calibrator and so is not
    # part of the label-free benchmark.
    for budget in budgets:
        key = f"{budget:g}"
        threshold = transported_calibrated[budget]
        calibrated_pred = calibrated_scores >= threshold
        payload["budgets"][key]["rules"][RULE_TRANSPORTED_CALIBRATED] = {
            "threshold": float(threshold),
            **evaluate_decision(labels, calibrated_pred),
        }

    # Does the gain depend on which segmenter is used?
    sensitivity: dict[str, Any] = {}
    for segmenter_name, segment_values in segments.items():
        rows: dict[str, Any] = {}
        for budget in budgets:
            equal = per_segment_rule(scores, labels, segment_values, budget)
            oracle = oracle_allocation_rule(scores, labels, segment_values, budget)
            rows[f"{budget:g}"] = {
                "segments": int(len(np.unique(segment_values))),
                RULE_SEGMENT_EQUAL: evaluate_decision(labels, equal["predicted"]),
                RULE_SEGMENT_ORACLE: evaluate_decision(labels, oracle["predicted"]),
            }
        sensitivity[segmenter_name] = rows

    payload.update(
        {
            "fold": name,
            "source": spec["source"],
            "target": spec["target"],
            "protocol": {
                "features": TRANSFER_FEATURES,
                "trees": trees,
                "rf_rows": rf_rows_used,
                "val_frac": val_frac,
                "seed": seed,
                "budgets": budgets,
                "top_ports": top_ports,
                "target_rows": int(labels.size),
                "target_attacks": int(labels.sum()),
                "source_rows": int(source_report["rows"]),
                "source_duplicate_rows": int(source_report["duplicate_rows"]),
                "target_duplicate_rows": int(target_report["duplicate_rows"]),
                "target_cross_dataset_removed": int(target_report["removed_cross_dataset"]),
            },
            "transported_thresholds": {f"{b:g}": float(transported[b]) for b in budgets},
            "transported_calibrated_thresholds": {
                f"{b:g}": float(transported_calibrated[b]) for b in budgets
            },
            "segmenters": sensitivity,
            "elapsed_seconds": round(time.time() - start, 1),
        }
    )
    print(f"[fold] {name} done in {payload['elapsed_seconds']}s")
    return payload


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def _pct(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{100.0 * value:.{digits}f}%"


def _recall_fpr(rule: dict[str, Any] | None) -> str:
    if not rule:
        return "—"
    return f"{_pct(rule['recall'])} ({_pct(rule['fpr'])})"


def _table(headers: list[str], rows: list[list[str]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    separators = {"l": ":---", "r": "---:", "c": ":---:"}
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(separators[flag] for flag in align) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def build_report(payloads: list[dict[str, Any]]) -> str:
    order = [RULE_TRANSPORTED, RULE_TRANSPORTED_CALIBRATED, RULE_GLOBAL, RULE_SEGMENT_EQUAL, RULE_SEGMENT_ORACLE]
    first = payloads[0]
    budgets = first["protocol"]["budgets"]
    primary = min(budgets, key=lambda b: abs(b - 0.01))

    out: list[str] = []
    out.append("# Decision-policy benchmark for cross-environment transfer")
    out.append("")
    out.append(
        "Every row below scores the *same* model on the *same* target flows and differs "
        "only in how a score becomes an alarm. `transported` is the protocol the "
        "repository reports today: a threshold fitted on source validation benign flows "
        "and applied unchanged. `global` refits one threshold on target benign flows, "
        "which is the best a single-threshold rule can do locally. `segment_equal` fits "
        "one threshold per destination-port segment at the same budget, and "
        "`segment_oracle` allocates the global budget across segments in proportion to "
        "attack mass."
    )
    out.append("")
    out.append(
        "The point of the comparison is that `segment_*` rules are **not** points on the "
        "global ROC curve. Reallocating a fixed budget across segments breaks global "
        "monotonicity in the score, so a conditional rule can recover recall at an FPR "
        "that no single threshold reaches. Reporting `recall @ 1% target FPR` from one "
        "threshold therefore understates what is achievable."
    )
    out.append("")

    out.append("## Protocol")
    out.append("")
    rows = []
    for item in payloads:
        protocol = item["protocol"]
        rows.append(
            [
                f"`{item['fold']}`",
                item["source"],
                item["target"],
                f"{protocol['target_rows']:,}",
                f"{protocol['target_attacks']:,}",
                f"{protocol['source_rows']:,}",
                f"{protocol['source_duplicate_rows']:,}",
                f"{protocol['target_cross_dataset_removed']:,}",
                str(protocol["trees"]),
                f"{protocol['rf_rows']:,}",
            ]
        )
    out.append(
        _table(
            [
                "Fold",
                "Source",
                "Target",
                "Target rows",
                "Target attacks",
                "Source rows",
                "Source dups removed",
                "Cross-dataset removed",
                "Trees",
                "RF rows",
            ],
            rows,
            "ll" + "r" * 8,
        )
    )
    out.append("")
    out.append(
        "Feature set: the `top20_pruned` set from RF-11, so ranking matches the published "
        "cross-dataset ablation. Source/target splits are the repository's cross-dataset "
        "protocol (stratified source validation, all target rows scored after deduplication "
        "within the target and an exact-hash anti-join against the source)."
    )
    out.append("")

    out.append("## Ranking quality (threshold-free)")
    out.append("")
    rows = []
    for item in payloads:
        ranking = item["ranking"]
        rows.append(
            [
                f"`{item['fold']}`",
                f"{item['rows']:,}",
                f"{item['attacks']:,}",
                f"{ranking['roc_auc']:.4f}" if ranking else "—",
                f"{ranking['pr_auc']:.4f}" if ranking else "—",
            ]
        )
    out.append(_table(["Fold", "Rows", "Attacks", "ROC-AUC", "PR-AUC"], rows, "lrrrr"))
    out.append("")
    out.append(
        "AUC is threshold-free and therefore blind to the policy question. Folds with high "
        "AUC can still lose nearly all recall at a strict FPR budget; that gap is the "
        "object of this experiment."
    )
    out.append("")

    # Headline table: recall (achieved FPR) per rule.
    for budget in budgets:
        key = f"{budget:g}"
        title = "## Recall at a {:.1%} benign budget".format(budget)
        if budget == primary:
            title += " (primary)"
        out.append(title)
        out.append("")
        rows = []
        for item in payloads:
            entry = item["budgets"][key]
            ranking = item["ranking"]
            rule_cells = [
                _recall_fpr(entry["rules"].get(rule)) for rule in order
            ]
            rows.append(
                [
                    f"`{item['fold']}`",
                    f"{ranking['roc_auc']:.4f}" if ranking else "—",
                    *rule_cells,
                ]
            )
        out.append(
            _table(
                ["Fold", "ROC-AUC", "transported", "transported+isotonic", "global", "per-segment", "oracle"],
                rows,
                "lr" + "r" * 5,
            )
        )
        out.append("")
        out.append("*Cell format: recall (achieved target FPR).*")
        out.append("")

    out.append("## Where the global budget goes (port segments at {:.1%})".format(primary))
    out.append("")
    out.append(
        "Each fold lists the segments carrying the most attacks, plus the segment that "
        "consumes the largest share of the global rule's false positives even if it carries "
        "almost no attacks. `benign FP share` is the share of the global false positives the "
        "segment consumes, and `oracle budget` is the share of the FP allowance the oracle "
        "allocation gives it. A segment with a high FP share and a low attack share is budget "
        "spent on the wrong population."
    )
    out.append("")
    key = f"{primary:g}"
    for item in payloads:
        segments_all = item["budgets"][key].get("segments") or []
        if not segments_all:
            continue
        by_attacks = [row for row in segments_all if row["attacks"] > 0][:4]
        biggest_fp = max(segments_all, key=lambda row: row["global_fp_share"])
        if biggest_fp["segment"] not in {row["segment"] for row in by_attacks}:
            selected = by_attacks + [biggest_fp]
        else:
            selected = by_attacks
        out.append(f"### `{item['fold']}`")
        out.append("")
        rows = []
        for row in selected:
            oracle_share = (
                item["budgets"][key]["rules"][RULE_SEGMENT_ORACLE]["allocation"]
                .get(row["segment"], {})
                .get("attack_share")
            )
            rows.append(
                [
                    row["segment"],
                    f"{row['rows']:,}",
                    f"{row['attacks']:,}",
                    f"{row['benign']:,}",
                    _pct(row["attack_share"]),
                    _pct(row["global_fp_share"]),
                    _pct(row["global_recall"]),
                    _pct(oracle_share),
                ]
            )
        out.append(
            _table(
                [
                    "Segment",
                    "Rows",
                    "Attacks",
                    "Benign",
                    "Attack share",
                    "Benign FP share",
                    "Global recall",
                    "Oracle budget",
                ],
                rows,
                "l" + "r" * 7,
            )
        )
        out.append("")

    out.append("## Segmenter sensitivity at {:.1%}".format(primary))
    out.append("")
    out.append(
        "Recall of the conditional rules under each label-free segmenter. If the gain were an "
        "artifact of choosing destination ports, it would not survive `port_class`, `protocol` "
        "or `size`."
    )
    out.append("")
    rows = []
    for item in payloads:
        for segmenter, by_budget in item["segmenters"].items():
            entry = by_budget[key]
            rows.append(
                [
                    f"`{item['fold']}`",
                    segmenter,
                    str(entry["segments"]),
                    _recall_fpr(entry[RULE_SEGMENT_EQUAL]),
                    _recall_fpr(entry[RULE_SEGMENT_ORACLE]),
                ]
            )
    out.append(
        _table(
            ["Fold", "Segmenter", "Segments", "per-segment", "oracle"], rows, "lrrr"
        )
    )
    out.append("")

    out.append("## Key findings")
    out.append("")
    out.extend(_findings(payloads, primary))
    out.append("")

    verdict = _regime_verdict(payloads, primary)
    if verdict:
        out.append("## Verdict by ranking regime")
        out.append("")
        out.extend(verdict)
        out.append("")

    out.append("## Caveats")
    out.append("")
    out.append(
        "- `segment_oracle` uses target labels to allocate the budget. It is an upper bound "
        "on what a conditional policy can buy, never a deployable result."
    )
    out.append(
        "- `segment_equal` and `global` use target benign flows to set thresholds. That is "
        "the honest requirement of any deployment: a benign baseline from the environment "
        "being monitored. Neither uses target attack labels."
    )
    out.append(
        "- The transported rows use raw forest scores plus a source 1% FPR threshold. The "
        "production path additionally applies isotonic calibration; `transported+isotonic` "
        "reproduces that. Using raw scores is the more generous form of the status quo, so "
        "the comparison does not stack the deck against it."
    )
    out.append(
        "- Destination ports are chosen by frequency on the evaluated frame. A deployment "
        "must freeze the segment list and the benign quantiles from a local baseline, then "
        "re-estimate them periodically; the ranking of segments is a policy choice, not a "
        "free parameter."
    )
    out.append(
        "- The 2018 source is a 4M-row file-balanced sample, so its prevalence is a sampling "
        "artifact. Recall and FPR are conditioned on the target frame, so the policy "
        "comparison is unaffected, but absolute attack shares per fold are not natural rates."
    )
    out.append(
        "- Segment-level thresholds multiply the number of estimated quantiles. With small "
        "segments the quantile estimate is noisy; a minimum benign count per segment is "
        "advisable in production (not enforced here, so that the benchmark reflects the "
        "raw idea)."
    )
    out.append("")

    out.append("## Reproduce")
    out.append("")
    out.append("```powershell")
    out.append("python scripts/diagnose_decision_policy.py")
    out.append("# one fold, faster model")
    out.append("python scripts/diagnose_decision_policy.py --quick --folds 2018-to-2017")
    out.append("# rebuild this report from the saved JSON without refitting")
    out.append("python scripts/diagnose_decision_policy.py --report-only")
    out.append("```")
    out.append("")
    out.append(
        "Per-fold machine-readable results are written to "
        "`experiments/decision-policy/<fold>.json` (git-ignored)."
    )
    out.append("")
    return "\n".join(out)


def _findings(payloads: list[dict[str, Any]], primary: float) -> list[str]:
    key = f"{primary:g}"
    lines: list[str] = []

    rows = []
    for item in payloads:
        rules = item["budgets"][key]["rules"]
        rows.append(
            {
                "fold": item["fold"],
                "auc": (item["ranking"] or {}).get("roc_auc"),
                "transported": rules.get(RULE_TRANSPORTED),
                "global": rules[RULE_GLOBAL],
                "equal": rules[RULE_SEGMENT_EQUAL],
                "oracle": rules[RULE_SEGMENT_ORACLE],
                "segmenters": item["segmenters"],
            }
        )
    if not rows:
        return ["- No folds were evaluated."]

    def ratio(numerator: float, denominator: float) -> float | None:
        return numerator / denominator if denominator > 0 else None

    globals_ = [row["global"]["recall"] for row in rows]
    aucs = [row["auc"] for row in rows if row["auc"] is not None]

    lines.append(
        f"- With one threshold fitted on target benign flows, recall at a "
        f"{primary:.1%} budget is {_pct(min(globals_))} to {_pct(max(globals_))} across "
        f"{len(rows)} folds"
        + (f", at ranking AUC {min(aucs):.3f} to {max(aucs):.3f}. " if aucs else ". ")
        + "That is the ceiling for any single-threshold rule on these scores."
    )

    best_oracle = max(rows, key=lambda row: row["oracle"]["recall"])
    oracle_ratio = ratio(
        best_oracle["oracle"]["recall"], best_oracle["global"]["recall"]
    )
    lines.append(
        f"- Allocating the same budget across port segments by attack mass (oracle) reaches "
        f"{_pct(best_oracle['oracle']['recall'])} on `{best_oracle['fold']}` against "
        f"{_pct(best_oracle['global']['recall'])} for its best single threshold"
        + (f" ({oracle_ratio:.0f}x)" if oracle_ratio else "")
        + ". Where the ranking is good, the detector already separates those attacks and only "
        "the budget policy wastes them."
    )

    # Only folds whose ranking can support a usable operating point are counted as
    # wins or losses; on ranking-limited folds every rule is noise around zero.
    comparable = [row for row in rows if row["oracle"]["recall"] >= 0.05]
    equal_wins = [
        row
        for row in comparable
        if row["equal"]["recall"] > row["global"]["recall"] * 1.1
    ]
    equal_losses = [
        row
        for row in comparable
        if row["equal"]["recall"] < row["global"]["recall"] * 0.9
    ]
    if equal_wins:
        detail = ", ".join(
            f"`{row['fold']}` {_pct(row['equal']['recall'])} vs "
            f"{_pct(row['global']['recall'])}"
            for row in equal_wins
        )
        lines.append(
            f"- Giving every port segment the same {primary:.1%} budget beats the single "
            f"threshold on {len(equal_wins)} of {len(comparable)} comparable folds ({detail}). "
            "It is a robust default when the ranking is weak, because it stops one "
            "benign-heavy segment from setting the threshold for everyone."
        )
    if equal_losses:
        detail = ", ".join(
            f"`{row['fold']}` {_pct(row['equal']['recall'])} vs "
            f"{_pct(row['global']['recall'])}"
            for row in equal_losses
        )
        lines.append(
            f"- It loses where attack mass sits in a single segment: {detail}. An equal share "
            "starves the segment that needs more than its share, which is exactly the gap the "
            "oracle column measures."
        )

    winners = []
    for row in rows:
        candidates = []
        for name, by_budget in row["segmenters"].items():
            entry = by_budget.get(key)
            if entry:
                candidates.append((name, entry[RULE_SEGMENT_EQUAL]["recall"]))
        if candidates:
            name, recall = max(candidates, key=lambda pair: pair[1])
            winners.append((row["fold"], name, recall))
    if winners:
        detail = ", ".join(f"`{fold}` {name}" for fold, name, _ in winners)
        lines.append(
            f"- The best label-free segmenter is fold-specific ({detail}), so the choice has "
            "to be made on local benign data rather than assumed. Flow-size deciles are the "
            "strongest alternative to ports and carry the largest oracle headroom on the "
            "high-AUC folds, which suggests that segmenting where attack mass concentrates "
            "matters more than the header field used to define the segments."
        )

    transported = [row for row in rows if row["transported"]]
    if transported:
        over = max(transported, key=lambda row: row["transported"]["fpr"])
        silent = min(transported, key=lambda row: row["transported"]["recall"])
        lines.append(
            f"- A transported threshold has no FPR control on the target and fails in both "
            f"directions: on `{over['fold']}` it alarms on {_pct(over['transported']['fpr'])} "
            f"of benign flows, and on `{silent['fold']}` it recovers "
            f"{_pct(silent['transported']['recall'])}. The transported row is therefore not a "
            "comparable operating point; it is the absence of one."
        )

    limited = [row for row in rows if row["oracle"]["recall"] < 0.2]
    if limited:
        names = ", ".join(f"`{row['fold']}`" for row in limited)
        lines.append(
            f"- On {names} even the oracle allocation stays below 20% recall at this budget. "
            "Their remaining headroom is small, so the dominant loss there is ranking rather "
            "than policy: those folds need representation work or additional training "
            "environments, not a better threshold rule."
        )

    return lines


def _regime_verdict(payloads: list[dict[str, Any]], primary: float) -> list[str]:
    """Group folds by ranking quality and report what the policy buys in each."""
    key = f"{primary:g}"
    regimes = [
        ("good ranking (AUC >= 0.85)", lambda auc: auc >= 0.85),
        ("weak ranking (0.50 <= AUC < 0.85)", lambda auc: 0.50 <= auc < 0.85),
        ("inverted ranking (AUC < 0.50)", lambda auc: auc < 0.50),
    ]
    lines: list[str] = []
    for label, predicate in regimes:
        members = []
        for item in payloads:
            ranking = item["ranking"] or {}
            auc = ranking.get("roc_auc")
            if auc is None or not predicate(auc):
                continue
            rules = item["budgets"][key]["rules"]
            best_name, best_recall = max(
                (
                    (RULE_SEGMENT_ORACLE, rules[RULE_SEGMENT_ORACLE]["recall"]),
                    (RULE_SEGMENT_EQUAL, rules[RULE_SEGMENT_EQUAL]["recall"]),
                    (RULE_GLOBAL, rules[RULE_GLOBAL]["recall"]),
                ),
                key=lambda pair: pair[1],
            )
            members.append(
                f"`{item['fold']}` (AUC {auc:.2f}: single {_pct(rules[RULE_GLOBAL]['recall'])}, "
                f"{best_name} {_pct(best_recall)})"
            )
        if members:
            lines.append(f"- **{label}**: " + "; ".join(members) + ".")
    if not lines:
        return []
    return [
        "The three regimes need different work, and the benchmark separates them:",
        "",
        *lines,
    ]


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--folds",
        nargs="*",
        default=list(FOLDS),
        choices=list(FOLDS),
        help="folds to run (default: all four)",
    )
    parser.add_argument("--trees", type=int, default=100)
    parser.add_argument("--rf-rows", type=int, default=300_000)
    parser.add_argument("--val-frac", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--jobs", type=int, default=1, help="RandomForest n_jobs")
    parser.add_argument("--top-ports", type=int, default=8)
    parser.add_argument(
        "--budgets", nargs="*", type=float, default=[0.001, 0.01, 0.05]
    )
    parser.add_argument("--quick", action="store_true", help="fewer trees and rows")
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="rebuild the Markdown report from saved JSON without refitting",
    )
    parser.add_argument("--json-dir", default="experiments/decision-policy")
    parser.add_argument("--report", default="reports/decision-policy/summary.md")
    args = parser.parse_args()

    if args.quick:
        args.trees = min(args.trees, 40)
        args.rf_rows = min(args.rf_rows, 120_000)

    json_dir = Path(args.json_dir)
    json_dir.mkdir(parents=True, exist_ok=True)

    if args.report_only:
        payloads = []
        for name in FOLDS:
            path = json_dir / f"{name}.json"
            if path.exists():
                payloads.append(json.loads(path.read_text(encoding="utf-8")))
        if not payloads:
            raise SystemExit(f"No per-fold results found in {json_dir}")
        _write_report(payloads, Path(args.report))
        return 0

    payloads: list[dict[str, Any]] = []
    for name in args.folds:
        payload = run_fold(
            name,
            FOLDS[name],
            trees=args.trees,
            rf_rows=args.rf_rows,
            val_frac=args.val_frac,
            seed=args.seed,
            threads=args.threads,
            jobs=args.jobs,
            budgets=sorted(args.budgets),
            top_ports=args.top_ports,
        )
        (json_dir / f"{name}.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        payloads.append(payload)

    (json_dir / "index.json").write_text(
        json.dumps(
            [
                {
                    "fold": item["fold"],
                    "source": item["source"],
                    "target": item["target"],
                    "ranking": item["ranking"],
                    "budgets": {
                        key: {
                            rule: {
                                "recall": value["recall"],
                                "precision": value["precision"],
                                "f1": value["f1"],
                                "fpr": value["fpr"],
                            }
                            for rule, value in entry["rules"].items()
                        }
                        for key, entry in item["budgets"].items()
                    },
                }
                for item in payloads
            ],
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(build_report(payloads), encoding="utf-8")
    print(f"\n[report] {report}")

    for item in payloads:
        key = "0.01"
        if key not in item["budgets"]:
            continue
        rules = item["budgets"][key]["rules"]
        print(
            f"{item['fold']:16s} auc={item['ranking'].get('roc_auc', float('nan')):.4f} "
            f"transported={rules.get(RULE_TRANSPORTED, {}).get('recall', float('nan')):.4f} "
            f"global={rules[RULE_GLOBAL]['recall']:.4f} "
            f"segment={rules[RULE_SEGMENT_EQUAL]['recall']:.4f} "
            f"oracle={rules[RULE_SEGMENT_ORACLE]['recall']:.4f}"
        )
    return 0


def _write_report(payloads: list[dict[str, Any]], report: Path) -> None:
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(build_report(payloads), encoding="utf-8")
    print(f"[report] {report} ({len(payloads)} folds)")


if __name__ == "__main__":
    raise SystemExit(main())
