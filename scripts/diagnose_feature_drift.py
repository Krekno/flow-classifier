"""Diagnostic: which selected features encode environment instead of attack?

A feature can look predictive on the source capture while being a proxy for
that capture's environment (MTU, TCP options, NIC offload, CICFlowMeter
version, which host opened the flow).  Such a feature transfers badly.

For every canonical feature this script reports three univariate ROC-AUCs:

* ``label_2018``  - attack vs benign inside CSE-CIC-IDS2018,
* ``label_2017``  - attack vs benign inside CIC-IDS2017,
* ``domain_benign`` - 2018 benign vs 2017 benign.

``domain_benign`` isolates capture drift from class separation: a feature that
splits benign traffic by dataset is environment-locked, whatever its label AUC.

    python scripts/diagnose_feature_drift.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.flowclassifier.schema import FEATURE_COLUMNS  # noqa: E402

SENTINEL = -999.0


def sample(path: str, dataset: str, rows: int, seed: int) -> pd.DataFrame:
    columns = ", ".join(f'"{column}"' for column in FEATURE_COLUMNS)
    con = duckdb.connect()
    try:
        frame = con.execute(
            f"""
            SELECT {columns}, binary_label
            FROM read_parquet(?)
            WHERE dataset = ?
            USING SAMPLE {int(rows)} ROWS (reservoir, {int(seed)})
            """,
            [path, dataset],
        ).fetchdf()
    finally:
        con.close()
    frame = frame.replace([np.inf, -np.inf], np.nan).fillna(SENTINEL)
    return frame


def safe_auc(y: np.ndarray, x: np.ndarray) -> float | None:
    if len(np.unique(y)) < 2 or len(np.unique(x)) < 2:
        return None
    return float(roc_auc_score(y, x))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-data", default="data/processed/cic-ids-2018-4m.parquet")
    parser.add_argument("--target-data", default="data/processed/dataset.parquet")
    parser.add_argument("--source", default="cic-ids-2018")
    parser.add_argument("--target", default="cic-ids-2017")
    parser.add_argument("--rows", type=int, default=300_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--json", default="experiments/cross-dataset-ablation/feature_drift.json"
    )
    args = parser.parse_args()

    source = sample(args.source_data, args.source, args.rows, args.seed)
    target = sample(args.target_data, args.target, args.rows, args.seed)
    print(f"[sample] source={len(source):,} target={len(target):,}")

    y_source = source["binary_label"].to_numpy(dtype=np.int8)
    y_target = target["binary_label"].to_numpy(dtype=np.int8)
    benign = np.concatenate([y_source == 0, y_target == 0])
    is_source_benign = np.concatenate(
        [np.ones(int((y_source == 0).sum())), np.zeros(int((y_target == 0).sum()))]
    )

    rows: list[dict[str, Any]] = []
    for feature in FEATURE_COLUMNS:
        x_source = source[feature].to_numpy(dtype=np.float64)
        x_target = target[feature].to_numpy(dtype=np.float64)
        combined = np.concatenate([x_source, x_target])

        label_source = safe_auc(y_source, x_source)
        label_target = safe_auc(y_target, x_target)
        domain_benign = safe_auc(is_source_benign, combined[benign])
        domain_all = safe_auc(
            np.concatenate(
                [np.ones(len(y_source), dtype=np.int8), np.zeros(len(y_target), dtype=np.int8)]
            ),
            combined,
        )

        # Signed AUCs: a sign flip across captures means the feature's direction
        # is not stable, so the source sign cannot be trusted on the target.
        sign_flip = (
            label_source is not None
            and label_target is not None
            and (label_source - 0.5) * (label_target - 0.5) < 0
        )
        strength = 0.0
        if label_source is not None and label_target is not None:
            strength = min(abs(label_source - 0.5), abs(label_target - 0.5))
        if sign_flip:
            strength = -strength
        domain = None if domain_benign is None else abs(domain_benign - 0.5)

        rows.append(
            {
                "feature": feature,
                "label_2018": label_source,
                "label_2017": label_target,
                "domain_benign": domain_benign,
                "domain_all": domain_all,
                "sign_flip": bool(sign_flip),
                "stable_strength": round(float(strength), 4),
                "domain_strength": None if domain is None else round(float(domain), 4),
                "transfer_score": (
                    None
                    if domain is None
                    else round(float(strength) - float(domain), 4)
                ),
            }
        )

    table = pd.DataFrame(rows)
    table = table.sort_values(
        ["transfer_score", "stable_strength"], ascending=False, na_position="last"
    )

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "rows_source": int(len(source)),
                "rows_target": int(len(target)),
                "features": rows,
                "top_by_transfer": table.head(20)["feature"].tolist(),
                "sign_flip_features": table.loc[
                    table["sign_flip"], "feature"
                ].tolist(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    pd.set_option("display.width", 200)
    print("\n== worst transfer (label signal minus benign-domain drift) ==")
    print(
        table.head(12)[
            [
                "feature",
                "label_2018",
                "label_2017",
                "domain_benign",
                "sign_flip",
                "transfer_score",
            ]
        ].to_string(index=False)
    )
    print("\n== best transfer ==")
    print(
        table.dropna(subset=["transfer_score"])
        .tail(12)[
            [
                "feature",
                "label_2018",
                "label_2017",
                "domain_benign",
                "sign_flip",
                "transfer_score",
            ]
        ]
        .iloc[::-1]
        .to_string(index=False)
    )

    selected = [
        "fwd_init_win_bytes",
        "fin_flag_count",
        "fwd_seg_size_min",
        "flow_bytes_per_s",
        "flow_iat_mean",
        "fwd_iat_min",
        "bwd_packet_length_std",
        "syn_flag_count",
        "bwd_init_win_bytes",
        "flow_iat_min",
        "rst_flag_count",
        "packet_length_std",
        "subflow_bwd_bytes",
        "bwd_packet_length_min",
        "packet_length_min",
        "flow_iat_std",
        "fwd_iat_mean",
        "fwd_packet_length_std",
        "fwd_act_data_pkts",
        "idle_max",
    ]
    print("\n== the report's top20_pruned set ==")
    subset = table[table["feature"].isin(selected)].copy()
    print(
        subset.sort_values("transfer_score", ascending=False)[
            [
                "feature",
                "label_2018",
                "label_2017",
                "domain_benign",
                "sign_flip",
                "transfer_score",
            ]
        ].to_string(index=False)
    )
    print(f"\n[mean transfer_score] selected={subset['transfer_score'].mean():.3f} "
          f"all={table['transfer_score'].mean():.3f}")
    print(f"[json] {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
