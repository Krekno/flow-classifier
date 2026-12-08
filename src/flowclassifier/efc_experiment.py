"""Energy-based Flow Classifier (EFC) experiment.

This is a separate experiment from the Random Forest pipeline.  EFC is a
single-class, benign-only anomaly detector: each flow is assigned an energy,
and a threshold is calibrated on validation benign traffic.

The implementation targets the scikit-learn package published by the EFC
authors, which has two practical quirks handled here:

* ``predict()`` is broken for binary models under NumPy 2.x, so energies are
  computed through the fitted sub-estimator directly.
* The package expects ``categorical_columns`` as positional indices.

References
----------
Pontes et al., "A New Method for Flow-Based Network Intrusion Detection Using
the Inverse Potts Model", IEEE TNSM, 2021.

Souza et al., "A novel open set energy-based flow classifier for network
intrusion detection", Computers & Security, 2025.
"""
from __future__ import annotations

import json
import time
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve
from sklearn.utils.validation import check_array

from .schema import FEATURE_COLUMNS, prepare_features
from .train import _json_default, _metrics_at, _per_group

SPLIT_COLUMNS = {"time": "split_time", "day": "split_day"}
METADATA_COLUMNS = [
    "binary_label",
    "original_label",
    "dataset",
    "source_file",
    "date",
    "split_time",
    "split_day",
]
MIN_LABEL_ROWS = 200
SENTINEL = -999.0


def _require_efc():
    try:
        from efc import EnergyBasedFlowClassifier
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise ImportError(
            "The EFC experiment needs the 'efc' package. Install it with:\n"
            "  python -m pip install 'cython>=3.0' setuptools wheel\n"
            "  python -m pip install --no-build-isolation "
            "\"git+https://github.com/EnergyBasedFlowClassifier/EFC-package.git\""
        ) from exc
    return EnergyBasedFlowClassifier


def _load_frame(path: str | Path) -> pd.DataFrame:
    columns = FEATURE_COLUMNS + METADATA_COLUMNS
    df = pd.read_parquet(path, columns=columns)
    for column in ("dataset", "source_file", "original_label", "split_time", "split_day"):
        df[column] = df[column].astype("category")
    return df


def _sample(df: pd.DataFrame, n: int | None, seed: int) -> pd.DataFrame:
    """Sample at most ``n`` rows; ``None`` or ``0`` means no cap."""
    if n is None or n <= 0 or len(df) <= n:
        return df
    return df.sample(n=n, random_state=seed)


def _sample_per_group(
    df: pd.DataFrame, n: int | None, seed: int, column: str
) -> pd.DataFrame:
    """Cap rows per group so days or datasets stay represented."""
    if n is None or n <= 0 or df.empty:
        return df
    parts = [
        _sample(group, n, seed)
        for _, group in df.groupby(column, observed=True)
    ]
    return pd.concat(parts) if parts else df


def _sample_per_dataset(df: pd.DataFrame, n: int | None, seed: int) -> pd.DataFrame:
    """Cap rows per dataset so both domains stay represented."""
    return _sample_per_group(df, n, seed, "dataset")


def _sample_balanced(df: pd.DataFrame, total: int, seed: int) -> pd.DataFrame:
    """Sample roughly ``total`` rows with equal weight per dataset."""
    if df.empty or total is None or total <= 0:
        return df
    names = list(df["dataset"].astype(str).unique())
    per_dataset = max(total // max(len(names), 1), 1)
    parts = [_sample(group, per_dataset, seed) for _, group in df.groupby("dataset", observed=True)]
    return pd.concat(parts) if parts else df


def _reference_values(X: np.ndarray, protocol_index: int) -> np.ndarray:
    """Per-column fill values used in place of the missing-value sentinel."""
    reference = np.zeros(X.shape[1], dtype=np.float64)
    for j in range(X.shape[1]):
        column = X[:, j]
        values = column[column != SENTINEL]
        if values.size == 0:
            reference[j] = 0.0
        elif j == protocol_index:
            reference[j] = float(np.bincount(values.astype(np.int64)).argmax())
        else:
            reference[j] = float(np.nanmedian(values))
    return reference


def _impute(X: np.ndarray, reference: np.ndarray) -> np.ndarray:
    X = X.copy()
    mask = X == SENTINEL
    for j in np.where(mask.any(axis=0))[0]:
        X[mask[:, j], j] = reference[j]
    return X


def _efc_energies(classifier: Any, X: np.ndarray) -> np.ndarray:
    """Compute energies without the broken binary ``predict`` path."""
    transformed = classifier.preprocessor_.transform(check_array(X)).astype("int64")
    return classifier.estimators_[0]._compute_energy(transformed)


def _to_score(energies: np.ndarray, benign_reference: np.ndarray) -> np.ndarray:
    """Convert energies to a bounded anomaly score in ``[0, 1]``.

    The score is the empirical CDF of the validation benign energies:
    ``0.0`` means the energy is below every benign flow, ``1.0`` means it is
    at or above all of them, so higher energy yields a higher score.  The
    transform is monotone, so ROC-AUC and PR-AUC are unchanged, but the score
    lives in ``[0, 1]`` and can share a contract with the calibrated RF
    probability.
    """
    if benign_reference.size == 0:
        return np.zeros_like(energies, dtype=np.float64)
    index = np.searchsorted(benign_reference, energies, side="right")
    return index / float(benign_reference.size)


def _energies_for_frame(
    classifier: Any,
    df: pd.DataFrame,
    reference: np.ndarray,
    *,
    chunk_rows: int = 200_000,
) -> np.ndarray:
    """Compute EFC energies in chunks to bound peak memory on large tests."""
    frame = df.reset_index(drop=True)
    energies = np.empty(len(frame), dtype=np.float64)
    step = max(int(chunk_rows), 1)
    for start in range(0, len(frame), step):
        part = frame.iloc[start : start + step]
        X = _impute(
            prepare_features(part, sentinel=SENTINEL).astype("float64"), reference
        )
        energies[start : start + step] = _efc_energies(classifier, X)
    return energies


def _breakdown(
    df: pd.DataFrame,
    scores: np.ndarray,
    threshold: float,
    group_column: str,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, group in df.groupby(group_column, observed=True):
        idx = group.index
        y = group["binary_label"].to_numpy(dtype=np.int8)
        metrics = _metrics_at(y, scores[idx], threshold)
        out.append({"name": str(name), **metrics})
    out.sort(key=lambda item: item["rows"], reverse=True)
    return out


def _score_rf(model_path: str | Path, df: pd.DataFrame) -> tuple[np.ndarray, dict[str, Any]]:
    bundle = joblib.load(model_path)
    X = prepare_features(
        df,
        sentinel=float(bundle.get("sentinel", SENTINEL)),
        feature_columns=bundle.get("features"),
    )
    probabilities = bundle["model"].predict_proba(X)[:, 1]
    calibrator = bundle.get("calibrator")
    if calibrator is not None:
        probabilities = np.clip(calibrator.predict(probabilities), 0.0, 1.0)
    return probabilities, bundle


def _load_external(path: str | Path, max_rows: int, seed: int) -> pd.DataFrame:
    con = duckdb.connect()
    con.execute("PRAGMA threads=8")
    frame = con.execute(
        f"""
        SELECT * FROM read_parquet('{Path(path).as_posix()}')
        USING SAMPLE reservoir({int(max_rows)} ROWS) REPEATABLE ({int(seed)})
        """
    ).fetchdf()
    con.close()
    return frame.reset_index(drop=True)


def run_efc_experiment(
    cfg: dict[str, Any],
    *,
    split: str = "time",
    max_train_benign: int = 100_000,
    max_eval_rows: int = 200_000,
    n_bins: int = 20,
    cutoff_quantile: float = 0.99,
    target_fpr: float = 0.01,
    external: str | Path | None = "data/processed/cic-ids-2018-4m.parquet",
    max_external_rows: int = 400_000,
    rf_model: str | Path | None = None,
    data_path: str | Path | None = None,
    out_dir: str | Path = "experiments/efc",
    report_dir: str | Path = "reports/efc",
    seed: int = 42,
    train_datasets: list[str] | None = None,
    eval_datasets: list[str] | None = None,
    train_dates: list[str] | None = None,
    val_dates: list[str] | None = None,
    test_dates: list[str] | None = None,
    val_frac: float = 0.15,
    include_train_date_attacks: bool = False,
) -> dict[str, Any]:
    """Fit a benign-only EFC and evaluate it on a temporal split.

    The threshold is the ``1 - target_fpr`` quantile of validation benign
    energies.  Attacks never influence fitting or threshold selection.

    ``train_datasets`` / ``eval_datasets`` restrict the experiment to the
    named source/target domains, which is how the leave-one-dataset-out folds
    are expressed.  Leave them as ``None`` for the combined protocol.

    Setting ``train_dates`` switches to a date-window protocol: benign flows
    from those ISO dates are fitted, an optional ``val_frac`` holdout (or
    ``val_dates``) calibrates the threshold, and ``test_dates`` plus attacks
    from the fit dates form the test set.  With ``val_frac=0`` the threshold
    is calibrated in-sample on the training benign energies.
    """
    start = time.time()
    split_col = SPLIT_COLUMNS[split]
    date_mode = bool(train_dates)
    path = Path(data_path) if data_path else Path(cfg["paths"]["processed"]) / "dataset.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Missing dataset: {path}")

    df = _load_frame(path)
    known = set(df["dataset"].astype(str).unique())
    for role, names in (("train", train_datasets), ("eval", eval_datasets)):
        if names:
            missing = sorted(set(names) - known)
            if missing:
                raise ValueError(f"Unknown {role} datasets: {missing}; available: {sorted(known)}")

    calibration = "holdout"
    if date_mode:
        if not 0.0 <= val_frac < 1.0:
            raise ValueError(f"val_frac must be in [0, 1), got {val_frac}")
        if val_dates and val_frac > 0:
            raise ValueError("Pass either val_dates or val_frac > 0, not both")

        date_values = df["date"].astype(str).to_numpy()
        known_dates = set(date_values)
        requested = list(train_dates or []) + list(val_dates or []) + list(test_dates or [])
        missing_dates = sorted(set(requested) - known_dates)
        if missing_dates:
            raise ValueError(
                f"Unknown dates: {missing_dates}; available: {sorted(known_dates)}"
            )

        train_pool = df[
            np.isin(date_values, train_dates) & (df["binary_label"] == 0)
        ].copy()
        if train_datasets:
            train_pool = train_pool[train_pool["dataset"].isin(train_datasets)]

        if val_dates:
            val_mask = np.isin(date_values, val_dates)
            val_benign = df[val_mask & (df["binary_label"] == 0)].copy()
            val_attack = df[val_mask & (df["binary_label"] == 1)].copy()
            if train_datasets:
                val_benign = val_benign[val_benign["dataset"].isin(train_datasets)]
                val_attack = val_attack[val_attack["dataset"].isin(train_datasets)]
            fit_pool = train_pool
            calibration = "dates"
        elif val_frac > 0:
            rng = np.random.default_rng(seed)
            holdout = rng.random(len(train_pool)) < val_frac
            val_benign = train_pool[holdout].copy()
            fit_pool = train_pool[~holdout].copy()
            val_attack = train_pool.iloc[0:0].copy()
            calibration = "holdout"
        else:
            fit_pool = train_pool
            val_benign = train_pool.copy()
            val_attack = train_pool.iloc[0:0].copy()
            calibration = "in_sample"

        if test_dates:
            test_mask = np.isin(date_values, test_dates)
        else:
            test_mask = ~df.index.isin(fit_pool.index)
        if include_train_date_attacks:
            test_mask = test_mask | (
                np.isin(date_values, train_dates)
                & (df["binary_label"].to_numpy() == 1)
            )
        test = df[test_mask].copy()
        if eval_datasets:
            test = test[test["dataset"].isin(eval_datasets)]

        overlap = test.index.intersection(fit_pool.index)
        if len(overlap):
            raise ValueError(
                f"Date-window test overlaps the fit pool on {len(overlap)} rows"
            )
        train_benign = fit_pool
    else:
        train_benign = df[(df[split_col] == "train") & (df["binary_label"] == 0)].copy()
        val_benign = df[(df[split_col] == "val") & (df["binary_label"] == 0)].copy()
        val_attack = df[(df[split_col] == "val") & (df["binary_label"] == 1)].copy()
        test = df[df[split_col] == "test"].copy()

        if train_datasets:
            train_benign = train_benign[train_benign["dataset"].isin(train_datasets)]
            val_benign = val_benign[val_benign["dataset"].isin(train_datasets)]
            val_attack = val_attack[val_attack["dataset"].isin(train_datasets)]
        if eval_datasets:
            test = test[test["dataset"].isin(eval_datasets)]

    del df

    if train_benign.empty or val_benign.empty or test.empty:
        raise ValueError(
            f"Empty split ({'date_window' if date_mode else split_col}): "
            f"train_benign={len(train_benign)}, val_benign={len(val_benign)}, "
            f"test={len(test)}"
        )

    group_col = "date" if date_mode else "dataset"
    train_benign = _sample_balanced(train_benign, max_train_benign, seed)
    val_benign = _sample_per_group(val_benign, max_eval_rows, seed, group_col)
    val_attack = _sample_per_group(val_attack, max_eval_rows, seed, group_col)
    test = _sample_per_group(test, max_eval_rows, seed, group_col)

    protocol_index = FEATURE_COLUMNS.index("protocol")
    EnergyBasedFlowClassifier = _require_efc()

    X_train = prepare_features(train_benign, sentinel=SENTINEL).astype("float64")
    reference = _reference_values(X_train, protocol_index)
    X_train = _impute(X_train, reference)
    y_train = np.zeros(len(X_train), dtype=np.int8)

    print(
        f"[efc] split={'date_window' if date_mode else split_col} "
        f"train_benign={len(X_train):,} "
        f"val_benign={len(val_benign):,} val_attack={len(val_attack):,} "
        f"test={len(test):,}"
    )
    classifier = EnergyBasedFlowClassifier(
        n_bins=n_bins, cutoff_quantile=cutoff_quantile, n_jobs=1
    )
    fit_start = time.time()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        classifier.fit(
            X_train,
            y_train,
            base_class=0,
            categorical_columns=[protocol_index],
        )
    fit_seconds = time.time() - fit_start
    print(f"[efc] fit completed in {fit_seconds:.1f}s")

    val_df = pd.concat([val_benign, val_attack], ignore_index=True)
    e_val = _energies_for_frame(classifier, val_df, reference)
    y_val = val_df["binary_label"].to_numpy(dtype=np.int8)
    benign_energies = np.sort(e_val[y_val == 0])

    s_val = _to_score(e_val, benign_energies)
    threshold = float(np.quantile(s_val[y_val == 0], 1.0 - target_fpr))
    threshold_0_001 = float(np.quantile(s_val[y_val == 0], 0.999))
    val_metrics = _metrics_at(y_val, s_val, threshold)
    val_metrics_0_001 = _metrics_at(y_val, s_val, threshold_0_001)
    val_per_group = _per_group(val_df, s_val, threshold, "validation")

    test = test.reset_index(drop=True)
    e_test = _energies_for_frame(classifier, test, reference)
    s_test = _to_score(e_test, benign_energies)
    y_test = test["binary_label"].to_numpy(dtype=np.int8)
    test_metrics = _metrics_at(y_test, s_test, threshold)
    test_per_group = _per_group(
        test,
        s_test,
        threshold,
        "date_window" if date_mode else f"combined_{split}",
    )
    test_per_group["by_date"] = _breakdown(test, s_test, threshold, "date")

    rf_baseline = None
    if rf_model:
        rf_probabilities, rf_bundle = _score_rf(rf_model, test)
        rf_baseline = {
            "artifact": str(rf_model),
            "threshold": float(rf_bundle["default_threshold"]),
            "metrics": _metrics_at(
                y_test, rf_probabilities, float(rf_bundle["default_threshold"])
            ),
        }

    external_results = None
    external_path = Path(external) if external else None
    if external_path and external_path.exists():
        ext = _load_external(external_path, max_external_rows, seed)
        e_ext = _energies_for_frame(classifier, ext, reference)
        y_ext = ext["binary_label"].to_numpy(dtype=np.int8)
        s_ext = _to_score(e_ext, benign_energies)
        oracle_threshold = float(np.quantile(s_ext[y_ext == 0], 1.0 - target_fpr))
        external_results = {
            "path": str(external_path),
            "rows": int(len(ext)),
            "attacks": int(y_ext.sum()),
            "at_threshold": _metrics_at(y_ext, s_ext, threshold),
            "at_oracle_fpr": {
                **_metrics_at(y_ext, s_ext, oracle_threshold),
                "target_fpr": target_fpr,
            },
            "per_file": _breakdown(ext, s_ext, threshold, "source_file"),
            "per_label": [
                item
                for item in _breakdown(ext, s_ext, threshold, "original_label")
                if item["rows"] >= MIN_LABEL_ROWS
            ],
        }
        print(
            f"[efc] external {external_path.name}: rows={len(ext):,} "
            f"auc={external_results['at_threshold']['roc_auc']:.4f} "
            f"f1={external_results['at_threshold']['f1']:.4f}"
        )
    elif external:
        print(f"[efc] external data not found, skipping: {external_path}")

    elapsed = time.time() - start
    fold_tag = ""
    if train_datasets or eval_datasets:
        source = "+".join(train_datasets) if train_datasets else "all"
        target = "+".join(eval_datasets) if eval_datasets else "all"
        fold_tag = f"_{source}_to_{target}"
    date_tag = ""
    if date_mode:
        target_dates = "+".join(test_dates) if test_dates else "rest"
        date_tag = f"_dates_{'+'.join(train_dates or [])}_to_{target_dates}"
    version = (
        datetime.now().strftime("%Y%m%d-%H%M%S")
        + f"_efc_{split}{fold_tag}{date_tag}"
    )
    output_dir = Path(out_dir) / version
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = Path(report_dir) / "runs" / f"{version}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)

    artifact = {
        "kind": "efc",
        "model": classifier,
        "features": FEATURE_COLUMNS,
        "sentinel": SENTINEL,
        "reference_values": reference.tolist(),
        "categorical_columns": [protocol_index],
        "benign_energies": benign_energies,
        "threshold": threshold,
        "target_fpr": target_fpr,
        "n_bins": n_bins,
        "cutoff_quantile": cutoff_quantile,
        "efc_cutoff": float(classifier.estimators_[0].cutoff_),
        "model_version": version,
        "train_rows": int(len(X_train)),
        "metrics": test_metrics,
        "created": datetime.now().isoformat(timespec="seconds"),
        "seed": seed,
        "mode": "date_window" if date_mode else "split",
        "calibration": calibration,
        "train_dates": list(train_dates) if date_mode else None,
        "test_dates": list(test_dates) if date_mode else None,
        "val_frac": val_frac if date_mode else None,
        "include_train_date_attacks": (
            include_train_date_attacks if date_mode else None
        ),
    }
    joblib.dump(artifact, output_dir / "model.joblib", compress=3)

    results: dict[str, Any] = {
        "version": version,
        "protocol": {
            "split": split_col,
            "mode": "date_window" if date_mode else "split",
            "calibration": calibration,
            "train_dates": list(train_dates) if date_mode else None,
            "test_dates": list(test_dates) if date_mode else None,
            "val_frac": val_frac if date_mode else None,
            "include_train_date_attacks": (
                include_train_date_attacks if date_mode else None
            ),
            "train_datasets": train_datasets or "all",
            "eval_datasets": eval_datasets or "all",
            "target_fpr": target_fpr,
            "threshold": threshold,
            "threshold_fpr_0.001": threshold_0_001,
            "n_bins": n_bins,
            "cutoff_quantile": cutoff_quantile,
            "efc_cutoff": float(classifier.estimators_[0].cutoff_),
            "train_rows": int(len(X_train)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test)),
            "fit_seconds": fit_seconds,
            "seed": seed,
        },
        "validation": {
            "at_target_fpr": val_metrics,
            "at_fpr_0.001": val_metrics_0_001,
            "per_group": val_per_group,
        },
        "test": {
            "at_threshold": test_metrics,
            "per_group": test_per_group,
        },
        "rf_baseline": rf_baseline,
        "external": external_results,
        "seconds": round(elapsed, 1),
    }
    (output_dir / "results.json").write_text(
        json.dumps(results, indent=2, default=_json_default) + "\n", encoding="utf-8"
    )
    markdown = _markdown(results)
    (output_dir / "summary.md").write_text(markdown, encoding="utf-8")
    report_path.write_text(markdown, encoding="utf-8")
    (Path(report_dir) / "latest.md").write_text(markdown, encoding="utf-8")
    print(f"[efc] wrote {output_dir} and {report_path} ({elapsed:.0f}s)")
    return results


def _fmt(value: float | None, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _markdown(results: dict[str, Any]) -> str:
    protocol = results["protocol"]
    val = results["validation"]["at_target_fpr"]
    test = results["test"]["at_threshold"]
    lines = [
        "# Energy-based Flow Classifier (EFC) experiment",
        "",
        "- Model: `efc` single-class, trained on benign flows only",
    ]
    if protocol.get("mode") == "date_window":
        calibration_note = f"- Calibration: `{protocol.get('calibration')}`"
        if protocol.get("calibration") == "holdout" and protocol.get("val_frac"):
            calibration_note += f", {protocol['val_frac']:.0%} benign holdout"
        if protocol.get("calibration") == "in_sample":
            calibration_note += " (threshold is not held out)"
        lines.extend(
            [
                f"- Fit dates (benign only): `{', '.join(protocol.get('train_dates') or [])}`",
                calibration_note,
                f"- Test dates: `{', '.join(protocol.get('test_dates') or [])}`"
                + (
                    ", plus attacks from the fit dates"
                    if protocol.get("include_train_date_attacks")
                    else ""
                ),
            ]
        )
    else:
        lines.extend(
            [
                f"- Split: `{protocol['split']}`",
                f"- Train datasets: `{protocol.get('train_datasets', 'all')}`, "
                f"eval datasets: `{protocol.get('eval_datasets', 'all')}`",
            ]
        )
    lines.extend(
        [
            f"- Training benign rows: {protocol['train_rows']:,}",
            f"- Energy bins: {protocol['n_bins']}, pseudocount quantile: {protocol['cutoff_quantile']}",
            f"- Threshold: {protocol['threshold']:.4f} (validation benign at {protocol['target_fpr']:.2%} FPR)",
            f"- EFC internal cutoff: {protocol['efc_cutoff']:.4f}",
            f"- Fit time: {protocol['fit_seconds']:.1f}s",
            "",
            "## Validation (threshold selection)",
        ]
    )
    if val["positives"] == 0:
        val_row = (
            f"| {val['threshold']:.4f} | — | — | — | {val['fpr']:.2%} | — | — |"
        )
    else:
        val_row = (
            f"| {val['threshold']:.4f} | {val['precision']:.3f} | "
            f"{val['recall']:.3f} | {val['f1']:.3f} | {val['fpr']:.2%} | "
            f"{_fmt(val['roc_auc'])} | {_fmt(val['pr_auc'])} |"
        )
    lines += [
        "",
        "| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|",
        val_row,
    ]
    if val["positives"] == 0:
        lines.append("")
        lines.append(
            "_Validation contains benign flows only; precision and recall are "
            "undefined, so the row shows the 1% FPR calibration point._"
        )
    lines += [
        "",
        "## Test",
        "",
        "| Model | Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        f"| EFC | {test['threshold']:.4f} | {test['precision']:.3f} | {test['recall']:.3f} | "
        f"{test['f1']:.3f} | {test['fpr']:.2%} | {_fmt(test['roc_auc'])} | {_fmt(test['pr_auc'])} |",
    ]
    rf = results.get("rf_baseline")
    if rf:
        m = rf["metrics"]
        lines.append(
            f"| RF (reference) | {rf['threshold']:.4f} | {m['precision']:.3f} | "
            f"{m['recall']:.3f} | {m['f1']:.3f} | {m['fpr']:.2%} | "
            f"{_fmt(m['roc_auc'])} | {_fmt(m['pr_auc'])} |"
        )
    lines.append("")

    by_dataset = results["test"]["per_group"].get("by_dataset", {})
    if by_dataset:
        lines.extend(
            [
                "## Test by dataset",
                "",
                "| Dataset | Rows | Recall | F1 | FPR | ROC-AUC |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for name, metrics in by_dataset.items():
            if metrics.get("roc_auc") is None:
                lines.append(
                    f"| {name} | {metrics.get('rows', 0):,} | — | — | "
                    f"{metrics.get('fpr', 0.0):.2%} | — |"
                )
            else:
                lines.append(
                    f"| {name} | {metrics['rows']:,} | {metrics['recall']:.3f} | "
                    f"{metrics['f1']:.3f} | {metrics['fpr']:.2%} | {metrics['roc_auc']:.4f} |"
                )
        lines.append("")

    by_date = results["test"]["per_group"].get("by_date", [])
    if by_date:
        lines.extend(
            [
                "## Test by date",
                "",
                "| Date | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for row in sorted(by_date, key=lambda item: str(item["name"])):
            auc = "—" if row.get("roc_auc") is None else f"{row['roc_auc']:.4f}"
            lines.append(
                f"| {row['name']} | {row['rows']:,} | {row['positives']:,} | "
                f"{row['recall']:.3f} | {row['f1']:.3f} | {row['fpr']:.2%} | {auc} |"
            )
        lines.append("")

    families = results["test"]["per_group"].get("by_original_label", [])
    if families:
        lines.extend(
            [
                "## Test by family",
                "",
                "| Family | Rows | Attack rows | Recall | FPR | Mean score |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for row in families[:25]:
            if row.get("attack_rows", 0) == 0:
                lines.append(
                    f"| {row['original_label']} | {row['rows']:,} | 0 | — | "
                    f"{row['fpr']:.2%} | — |"
                )
            else:
                lines.append(
                    f"| {row['original_label']} | {row['rows']:,} | {row['attack_rows']:,} | "
                    f"{row['recall']:.3f} | — | "
                    f"{row.get('mean_probability', float('nan')):.3f} |"
                )
        lines.append("")

    external = results.get("external")
    if external:
        point = external["at_threshold"]
        oracle = external["at_oracle_fpr"]
        lines.extend(
            [
                "## External: CSE-CIC-IDS2018",
                "",
                f"- Rows: {external['rows']:,} ({external['attacks']:,} attacks)",
                "",
                "| Threshold | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |",
                "|---|---:|---:|---:|---:|---:|---:|",
                f"| source {point['threshold']:.4f} | {point['precision']:.3f} | "
                f"{point['recall']:.3f} | {point['f1']:.3f} | {point['fpr']:.2%} | "
                f"{point['roc_auc']:.4f} | {point['pr_auc']:.4f} |",
                f"| oracle {oracle['threshold']:.4f} | {oracle['precision']:.3f} | "
                f"{oracle['recall']:.3f} | {oracle['f1']:.3f} | {oracle['fpr']:.2%} | "
                f"{oracle['roc_auc']:.4f} | {oracle['pr_auc']:.4f} |",
                "",
                "### External by file",
                "",
                "| File | Rows | Attacks | Recall | F1 | FPR | ROC-AUC |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for row in external["per_file"]:
            auc = "—" if row.get("roc_auc") is None else f"{row['roc_auc']:.4f}"
            lines.append(
                f"| {row['name']} | {row['rows']:,} | {row['positives']:,} | "
                f"{row['recall']:.3f} | {row['f1']:.3f} | {row['fpr']:.2%} | {auc} |"
            )
        lines.append("")
        lines.extend(
            [
                "### External by label",
                "",
                "| Label | Rows | Attack share | Recall / alarm rate |",
                "|---|---:|---:|---:|",
            ]
        )
        for row in external["per_label"][:20]:
            attack_share = row["positives"] / max(row["rows"], 1)
            if attack_share > 0.5:
                detection = f"{row['recall']:.3f}"
            else:
                detection = f"FPR {row['fpr']:.2%}"
            lines.append(
                f"| {row['name']} | {row['rows']:,} | {attack_share:.1%} | {detection} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Notes",
            "",
            "- EFC is a benign-only anomaly detector; it is complementary to the supervised RF.",
            "- The threshold is chosen on validation benign flows, never on attacks.",
            "- Scores are the empirical CDF of validation benign energies, not calibrated",
            "  probabilities, so Brier scores and absolute score values are not interpretable.",
            "- The external block uses the 4M 2018 sample built with `sample-external`.",
            "",
        ]
    )
    return "\n".join(lines)
