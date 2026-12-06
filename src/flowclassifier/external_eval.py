"""Score one or more saved artifacts on an external flow dataset."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

from .ingest import _configure, _p
from .schema import prepare_features

MIN_LABEL_ROWS = 200


def _point(y: np.ndarray, p: np.ndarray, threshold: float) -> dict[str, Any]:
    pred = p >= threshold
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    tn = int((~pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-12)
    fpr = fp / max(fp + tn, 1)
    return {
        "threshold": float(threshold),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "fpr": float(fpr),
    }


def _load_artifacts(paths: list[str | Path]) -> list[dict[str, Any]]:
    artifacts = []
    for path in paths:
        path = Path(path)
        bundle = joblib.load(path)
        artifacts.append(
            {
                "path": str(path),
                "model": bundle["model"],
                "calibrator": bundle.get("calibrator"),
                "features": bundle.get("features"),
                "sentinel": float(bundle.get("sentinel", -999.0)),
                "threshold": float(bundle["default_threshold"]),
                "version": bundle.get("model_version", path.parent.name),
                "train_rows": bundle.get("train_rows"),
                "test_rows": bundle.get("test_rows"),
                "reported_metrics": bundle.get("metrics"),
            }
        )
    reference = artifacts[0]["features"]
    for artifact in artifacts[1:]:
        if artifact["features"] != reference:
            raise ValueError("Artifacts do not share the same feature order")
    return artifacts


def _predict(artifact: dict[str, Any], X: np.ndarray) -> np.ndarray:
    probabilities = artifact["model"].predict_proba(X)[:, 1]
    calibrator = artifact["calibrator"]
    if calibrator is not None:
        probabilities = np.clip(calibrator.predict(probabilities), 0.0, 1.0)
    return probabilities


def evaluate_external(
    cfg: dict[str, Any],
    *,
    data_path: str | Path,
    model_paths: list[str | Path],
    out_dir: str | Path = "reports/external-2018",
    chunk_rows: int = 400_000,
) -> dict[str, Any]:
    """Evaluate saved artifacts on an external parquet file.

    The file must contain the canonical feature columns plus ``binary_label``,
    ``original_label``, ``source_file`` and ``date`` (as written by
    :func:`flowclassifier.ingest.sample_external`).
    """
    data_path = Path(data_path)
    if not data_path.exists():
        raise FileNotFoundError(f"Missing external data: {data_path}")
    artifacts = _load_artifacts(model_paths)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    _configure(con, cfg)
    files = con.execute(
        f"""
        SELECT source_file, COUNT(*) AS rows
        FROM read_parquet({_p(data_path)})
        GROUP BY source_file ORDER BY source_file
        """
    ).fetchall()
    if not files:
        raise ValueError("External data is empty")

    y_parts: list[np.ndarray] = []
    p_parts: list[list[np.ndarray]] = [[] for _ in artifacts]
    file_names: list[str] = []
    file_parts: list[np.ndarray] = []
    date_names: list[str] = []
    date_parts: list[np.ndarray] = []
    label_names: list[str] = []
    label_index: dict[str, int] = {}
    label_parts: list[np.ndarray] = []

    t0 = time.time()
    for file_name, rows in files:
        print(f"[external] {file_name}: {rows:,} rows")
        for offset in range(0, int(rows), chunk_rows):
            frame = con.execute(
                f"""
                SELECT * FROM read_parquet({_p(data_path)})
                WHERE source_file = ? LIMIT ? OFFSET ?
                """,
                [file_name, int(chunk_rows), int(offset)],
            ).fetchdf()
            if frame.empty:
                continue
            y = frame["binary_label"].to_numpy(dtype=np.int8)
            X = prepare_features(
                frame,
                sentinel=artifacts[0]["sentinel"],
                feature_columns=artifacts[0]["features"],
            )
            y_parts.append(y)
            for i, artifact in enumerate(artifacts):
                p_parts[i].append(_predict(artifact, X))

            labels = frame["original_label"].fillna("(missing)").astype(str).to_numpy()
            dates = frame["date"].astype(str).to_numpy()
            if file_name not in file_names:
                file_names.append(file_name)
            file_codes = np.full(len(y), file_names.index(file_name), dtype=np.int16)
            date_codes = np.empty(len(y), dtype=np.int16)
            for date in np.unique(dates):
                if date not in date_names:
                    date_names.append(date)
                date_codes[dates == date] = date_names.index(date)
            label_codes = np.empty(len(y), dtype=np.int16)
            for label in np.unique(labels):
                if label not in label_index:
                    label_index[label] = len(label_names)
                    label_names.append(label)
                label_codes[labels == label] = label_index[label]
            file_parts.append(file_codes)
            date_parts.append(date_codes)
            label_parts.append(label_codes)

    y = np.concatenate(y_parts)
    file_codes = np.concatenate(file_parts)
    date_codes = np.concatenate(date_parts)
    label_codes = np.concatenate(label_parts)
    probabilities = [np.concatenate(parts) for parts in p_parts]

    results: dict[str, Any] = {
        "data": {
            "path": str(data_path),
            "rows": int(len(y)),
            "attacks": int(y.sum()),
            "benign": int(len(y) - y.sum()),
            "files": file_names,
            "dates": sorted(date_names),
        },
        "models": {},
    }

    for artifact, p in zip(artifacts, probabilities):
        auc = float(roc_auc_score(y, p)) if len(np.unique(y)) > 1 else None
        pr_auc = float(average_precision_score(y, p)) if auc is not None else None
        fprs, tprs, thresholds = roc_curve(y, p)
        idx = int(np.searchsorted(fprs, 0.01, side="right") - 1)
        oracle_threshold = float(thresholds[max(idx, 0)])

        per_file = []
        for i, name in enumerate(file_names):
            mask = file_codes == i
            yy, pp = y[mask], p[mask]
            point = _point(yy, pp, artifact["threshold"])
            per_file.append(
                {
                    "file": name,
                    "rows": int(mask.sum()),
                    "attacks": int(yy.sum()),
                    "roc_auc": float(roc_auc_score(yy, pp)) if len(np.unique(yy)) > 1 else None,
                    **point,
                }
            )

        per_date = []
        for i, name in enumerate(date_names):
            mask = date_codes == i
            yy, pp = y[mask], p[mask]
            point = _point(yy, pp, artifact["threshold"])
            per_date.append(
                {
                    "date": name,
                    "rows": int(mask.sum()),
                    "attacks": int(yy.sum()),
                    "roc_auc": float(roc_auc_score(yy, pp)) if len(np.unique(yy)) > 1 else None,
                    **point,
                }
            )
        per_date.sort(key=lambda row: row["date"])

        per_label = []
        for i, name in enumerate(label_names):
            mask = label_codes == i
            if int(mask.sum()) < MIN_LABEL_ROWS:
                continue
            point = _point(y[mask], p[mask], artifact["threshold"])
            per_label.append(
                {
                    "label": name,
                    "rows": int(mask.sum()),
                    "attack_share": float(y[mask].mean()),
                    "mean_probability": float(p[mask].mean()),
                    **point,
                }
            )
        per_label.sort(key=lambda row: row["rows"], reverse=True)

        results["models"][artifact["version"]] = {
            "artifact": artifact["path"],
            "threshold": artifact["threshold"],
            "train_rows": artifact["train_rows"],
            "test_rows": artifact["test_rows"],
            "roc_auc": auc,
            "pr_auc": pr_auc,
            "at_default": _point(y, p, artifact["threshold"]),
            "at_fixed_0_5": _point(y, p, 0.5),
            "at_fpr_0_01": {
                "threshold": oracle_threshold,
                **_point(y, p, oracle_threshold),
            },
            "per_file": per_file,
            "per_date": per_date,
            "per_label": per_label,
        }
        print(
            f"[external] {artifact['version']}: AUC={auc:.4f} "
            f"F1@default={results['models'][artifact['version']]['at_default']['f1']:.4f} "
            f"FPR={results['models'][artifact['version']]['at_default']['fpr']:.4%}"
        )

    elapsed = round(time.time() - t0, 1)
    results["seconds"] = elapsed
    (out_path / "results.json").write_text(
        json.dumps(results, indent=2, default=lambda value: float(value)) + "\n",
        encoding="utf-8",
    )
    (out_path / "summary.md").write_text(_markdown(results), encoding="utf-8")
    print(f"[external] wrote {out_path / 'results.json'} and summary.md ({elapsed:.0f}s)")
    return results


def _markdown(results: dict[str, Any]) -> str:
    data = results["data"]
    lines = [
        "# External evaluation: CSE-CIC-IDS-2018",
        "",
        f"- Rows: {data['rows']:,}",
        f"- Attacks: {data['attacks']:,} ({data['attacks'] / max(data['rows'], 1):.2%})",
        f"- Files: {len(data['files'])}",
        f"- Dates: {data['dates'][0]} to {data['dates'][-1]}",
        "- Sampling: 400,000 reservoir-sampled rows per file, so file composition",
        "  is balanced rather than the natural prevalence of the raw dataset.",
        "",
        "## At the model's own threshold",
        "",
        "| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, model in results["models"].items():
        point = model["at_default"]
        lines.append(
            f"| {name} | {model['threshold']:.3f} | {point['precision']:.3f} | "
            f"{point['recall']:.3f} | {point['f1']:.3f} | {point['fpr']:.2%} | "
            f"{model['roc_auc']:.4f} | {model['pr_auc']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## At 1% FPR on 2018 (threshold fitted on this sample; oracle)",
            "",
            "| Model | Threshold | Precision | Recall | F1 | FPR |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, model in results["models"].items():
        point = model["at_fpr_0_01"]
        lines.append(
            f"| {name} | {point['threshold']:.3f} | {point['precision']:.3f} | "
            f"{point['recall']:.3f} | {point['f1']:.3f} | {point['fpr']:.2%} |"
        )
    lines.append("")

    headline_name, headline = next(iter(results["models"].items()))
    lines.extend(
        [
            f"## Per file: {headline_name}",
            "",
            "| File | Rows | Attacks | ROC-AUC | F1 | FPR | Recall |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in headline["per_file"]:
        auc = "—" if row["roc_auc"] is None else f"{row['roc_auc']:.4f}"
        lines.append(
            f"| {row['file']} | {row['rows']:,} | {row['attacks']:,} | {auc} | "
            f"{row['f1']:.3f} | {row['fpr']:.2%} | {row['recall']:.3f} |"
        )
    lines.append("")

    lines.extend(
        [
            f"## Per label: {headline_name}",
            "",
            "| Label | Rows | Attack share | Mean p | Alarm rate |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for row in headline["per_label"][:20]:
        lines.append(
            f"| {row['label']} | {row['rows']:,} | {row['attack_share']:.1%} | "
            f"{row['mean_probability']:.3f} | {row['recall'] if row['attack_share'] > 0.5 else row['fpr']:.2%} |"
        )
    lines.append("")
    return "\n".join(lines)
