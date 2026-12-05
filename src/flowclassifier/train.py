"""Random Forest training, calibration and evaluation."""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)

from .config import enabled_datasets, ensure_directories
from .schema import FEATURE_COLUMNS, prepare_features

SPLIT_COLUMNS = {"time": "split_time", "day": "split_day"}


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.ndarray,)):
        return value.tolist()
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    return str(value)


def load_frame(cfg: dict[str, Any]) -> pd.DataFrame:
    path = Path(cfg["paths"]["processed"]) / "dataset.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}. Run ingest/dedup/build first.")
    columns = FEATURE_COLUMNS + [
        "binary_label",
        "original_label",
        "dataset",
        "source_file",
        "date",
        "row_hash",
        "split_time",
        "split_day",
    ]
    df = pd.read_parquet(path, columns=columns)
    for column in ("dataset", "source_file", "original_label", "split_time", "split_day"):
        df[column] = df[column].astype("category")
    return df


def _xy(df: pd.DataFrame, sentinel: float) -> tuple[np.ndarray, np.ndarray]:
    return prepare_features(df, sentinel=sentinel), df["binary_label"].to_numpy(dtype=np.int8)


def _apply_calibration(probabilities: np.ndarray, calibrator: IsotonicRegression | None) -> np.ndarray:
    if calibrator is None:
        return probabilities
    return np.clip(calibrator.predict(probabilities), 0.0, 1.0)


def _best_f1_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, probabilities)
    f1 = 2.0 * precision * recall / np.maximum(precision + recall, 1e-12)
    if len(thresholds) == 0:
        return 0.5
    index = int(np.nanargmax(f1[:-1]))
    return float(thresholds[index])


def _threshold_for_fpr(y_true: np.ndarray, probabilities: np.ndarray, target: float) -> float:
    fpr, tpr, thresholds = roc_curve(y_true, probabilities)
    valid = np.isfinite(thresholds) & (fpr <= target)
    if not valid.any():
        return 1.0
    return float(thresholds[valid][int(np.argmax(tpr[valid]))])


def _metrics_at(y_true: np.ndarray, probabilities: np.ndarray, threshold: float) -> dict[str, Any]:
    y_pred = (probabilities >= threshold).astype(np.int8)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-12)
    specificity = tn / max(tn + fp, 1)
    fpr = fp / max(fp + tn, 1)
    accuracy = (tp + tn) / max(len(y_true), 1)
    if len(np.unique(y_true)) < 2:
        roc_auc = None
        pr_auc = None
    else:
        roc_auc = float(roc_auc_score(y_true, probabilities))
        pr_auc = float(average_precision_score(y_true, probabilities))
    return {
        "threshold": float(threshold),
        "rows": int(len(y_true)),
        "positives": int(y_true.sum()),
        "negatives": int(len(y_true) - y_true.sum()),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "specificity": float(specificity),
        "fpr": float(fpr),
        "accuracy": float(accuracy),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "brier": float(brier_score_loss(y_true, probabilities)),
    }


def _threshold_table(
    y_val: np.ndarray,
    p_val: np.ndarray,
    thresholds_config: dict[str, Any],
) -> dict[str, Any]:
    f1_threshold = _best_f1_threshold(y_val, p_val)
    table: dict[str, Any] = {
        "fixed": {
            "threshold": float(thresholds_config.get("fixed", 0.5)),
            "metrics": _metrics_at(y_val, p_val, float(thresholds_config.get("fixed", 0.5))),
        },
        "f1": {
            "threshold": f1_threshold,
            "metrics": _metrics_at(y_val, p_val, f1_threshold),
        },
    }
    for target in (0.01, 0.001):
        threshold = _threshold_for_fpr(y_val, p_val, target)
        table[f"fpr_{target}"] = {
            "threshold": threshold,
            "target_fpr": target,
            "metrics": _metrics_at(y_val, p_val, threshold),
        }
    for entry in table.values():
        entry["evaluated_on"] = "validation"
    return table


def _per_group(
    df: pd.DataFrame,
    probabilities: np.ndarray,
    threshold: float,
    dataset: str,
) -> dict[str, Any]:
    """Per-dataset and per-original-label statistics at the chosen threshold."""
    out: dict[str, Any] = {"dataset": dataset}
    frame = df[["original_label", "binary_label"]].copy()
    frame["probability"] = probabilities
    frame["predicted"] = (probabilities >= threshold).astype(np.int8)

    by_dataset: dict[str, Any] = {}
    for name, group in df.groupby("dataset", observed=True):
        idx = group.index
        y = group["binary_label"].to_numpy(dtype=np.int8)
        p = probabilities[idx]
        if len(np.unique(y)) < 2:
            by_dataset[str(name)] = {
                "rows": int(len(y)),
                "positives": int(y.sum()),
                "mean_probability": float(p.mean()),
                "predicted_positive_rate": float((p >= threshold).mean()),
            }
        else:
            by_dataset[str(name)] = _metrics_at(y, p, threshold)
    out["by_dataset"] = by_dataset

    families: list[dict[str, Any]] = []
    for label, group in frame.groupby("original_label", observed=True):
        y = group["binary_label"].to_numpy(dtype=np.int8)
        pred = group["predicted"].to_numpy(dtype=np.int8)
        if y.sum() == 0:
            # Benign family: report false-positive rate.
            families.append(
                {
                    "original_label": str(label),
                    "rows": int(len(group)),
                    "attack_rows": 0,
                    "predicted_positive_rate": float(pred.mean()),
                    "fpr": float(pred.mean()),
                }
            )
        else:
            tp = int(((pred == 1) & (y == 1)).sum())
            fn = int(((pred == 0) & (y == 1)).sum())
            families.append(
                {
                    "original_label": str(label),
                    "rows": int(len(group)),
                    "attack_rows": int(y.sum()),
                    "detected": tp,
                    "recall": float(tp / max(tp + fn, 1)),
                    "predicted_positive_rate": float(pred.mean()),
                    "mean_probability": float(group["probability"].mean()),
                }
            )
    families.sort(key=lambda item: item["rows"], reverse=True)
    out["by_original_label"] = families
    return out


def _save_plots(
    run_dir: Path,
    y_true: np.ndarray,
    probabilities: np.ndarray,
    threshold: float,
    feature_importance: np.ndarray,
) -> None:
    fpr, tpr, _ = roc_curve(y_true, probabilities)
    precision, recall, _ = precision_recall_curve(y_true, probabilities)

    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot(fpr, tpr, label=f"AUC={roc_auc_score(y_true, probabilities):.4f}")
    ax.plot([0, 1], [0, 1], linestyle="--", color="grey")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title("ROC")
    ax.legend()
    fig.tight_layout()
    fig.savefig(run_dir / "roc_curve.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot(recall, precision, label=f"AP={average_precision_score(y_true, probabilities):.4f}")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("Precision-recall")
    ax.legend()
    fig.tight_layout()
    fig.savefig(run_dir / "pr_curve.png", dpi=150)
    plt.close(fig)

    cm = confusion_matrix(y_true, (probabilities >= threshold).astype(np.int8), labels=[0, 1])
    fig, ax = plt.subplots(figsize=(4, 4))
    im = ax.imshow(cm, cmap="Blues")
    for (row, col), value in np.ndenumerate(cm):
        ax.text(col, row, f"{value:,}", ha="center", va="center")
    ax.set_xticks([0, 1], ["benign", "attack"])
    ax.set_yticks([0, 1], ["benign", "attack"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(f"Confusion matrix @ {threshold:.4f}")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(run_dir / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    prob_true, prob_pred = calibration_curve(y_true, probabilities, n_bins=10, strategy="quantile")
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot(prob_pred, prob_true, marker="o", label="model")
    ax.plot([0, 1], [0, 1], linestyle="--", color="grey", label="perfect")
    ax.set_xlabel("Mean predicted probability")
    ax.set_ylabel("Fraction positive")
    ax.set_title("Calibration")
    ax.legend()
    fig.tight_layout()
    fig.savefig(run_dir / "calibration.png", dpi=150)
    plt.close(fig)

    order = np.argsort(feature_importance)[::-1][:25]
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.barh([FEATURE_COLUMNS[i] for i in order][::-1], feature_importance[order][::-1])
    ax.set_xlabel("Impurity importance")
    ax.set_title("Top 25 features")
    fig.tight_layout()
    fig.savefig(run_dir / "feature_importance.png", dpi=150)
    plt.close(fig)


def fit_random_forest(
    cfg: dict[str, Any],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    *,
    n_estimators: int | None = None,
    max_train_rows: int | None = None,
) -> tuple[RandomForestClassifier, IsotonicRegression | None, dict[str, Any]]:
    model_cfg = cfg["model"]
    sentinel = float(model_cfg.get("sentinel", -999.0))
    if max_train_rows and len(train_df) > max_train_rows:
        train_df = train_df.sample(n=max_train_rows, random_state=int(cfg.get("seed", 42)))

    X_train, y_train = _xy(train_df, sentinel)
    X_val, y_val = _xy(val_df, sentinel)
    print(f"[train] train={len(X_train):,} val={len(X_val):,}")

    forest = RandomForestClassifier(
        n_estimators=int(n_estimators or model_cfg.get("n_estimators", 150)),
        max_depth=model_cfg.get("max_depth"),
        min_samples_leaf=int(model_cfg.get("min_samples_leaf", 50)),
        max_leaf_nodes=model_cfg.get("max_leaf_nodes"),
        max_features=model_cfg.get("max_features", "sqrt"),
        class_weight=model_cfg.get("class_weight"),
        bootstrap=bool(model_cfg.get("bootstrap", True)),
        n_jobs=int(model_cfg.get("n_jobs", -1)),
        random_state=int(model_cfg.get("random_state", cfg.get("seed", 42))),
    )
    start = time.time()
    forest.fit(X_train, y_train)
    elapsed = time.time() - start
    print(f"[train] fit completed in {elapsed / 60:.1f} min")

    p_val_raw = forest.predict_proba(X_val)[:, 1]
    calibrator: IsotonicRegression | None = None
    cal_cfg = cfg.get("calibration", {})
    if cal_cfg.get("method", "isotonic") == "isotonic" and len(np.unique(y_val)) == 2:
        rng = np.random.default_rng(int(cfg.get("seed", 42)))
        max_points = int(cal_cfg.get("max_points", 200_000))
        if len(p_val_raw) > max_points:
            idx = rng.choice(len(p_val_raw), size=max_points, replace=False)
            cal_y, cal_p = y_val[idx], p_val_raw[idx]
        else:
            cal_y, cal_p = y_val, p_val_raw
        # IsotonicRegression wants increasing x; sorting is internal.
        calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        calibrator.fit(cal_p, cal_y)
        print(f"[train] fitted isotonic calibration on {len(cal_p):,} validation rows")

    p_val = _apply_calibration(p_val_raw, calibrator)
    thresholds = _threshold_table(y_val, p_val, cfg.get("threshold", {}))
    meta = {
        "fit_seconds": elapsed,
        "train_rows": int(len(X_train)),
        "val_rows": int(len(X_val)),
        "n_estimators": int(forest.n_estimators),
        "thresholds": thresholds,
    }
    return forest, calibrator, meta


def _choose_threshold(cfg: dict[str, Any], thresholds: dict[str, Any]) -> float:
    primary = cfg.get("threshold", {}).get("primary", "f1")
    if primary == "fixed":
        return float(cfg.get("threshold", {}).get("fixed", 0.5))
    if primary == "f1":
        return float(thresholds["f1"]["threshold"])
    if primary == "fpr_0.01":
        return float(thresholds["fpr_0.01"]["threshold"])
    if primary == "fpr_0.001":
        return float(thresholds["fpr_0.001"]["threshold"])
    raise ValueError(f"Unknown threshold.primary: {primary}")


def save_run(
    cfg: dict[str, Any],
    run_name: str,
    forest: RandomForestClassifier,
    calibrator: IsotonicRegression | None,
    meta: dict[str, Any],
    test_metrics: dict[str, Any],
    per_group: dict[str, Any],
    threshold: float,
    *,
    test_rows: int,
) -> Path:
    directories = ensure_directories(cfg)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = directories["runs"] / f"{stamp}_{run_name}"
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    (run_dir / "per_group.json").write_text(
        json.dumps(per_group, indent=2, default=_json_default) + "\n", encoding="utf-8"
    )
    (run_dir / "thresholds.json").write_text(
        json.dumps(meta["thresholds"], indent=2, default=_json_default) + "\n", encoding="utf-8"
    )

    importance = forest.feature_importances_
    pd.DataFrame(
        {"feature": FEATURE_COLUMNS, "importance": importance}
    ).sort_values("importance", ascending=False).to_csv(
        run_dir / "feature_importance.csv", index=False
    )

    y_test = test_metrics["_y_true"]
    p_test = test_metrics["_p"]
    _save_plots(run_dir, y_test, p_test, threshold, importance)
    test_metrics = {k: v for k, v in test_metrics.items() if not k.startswith("_")}
    (run_dir / "metrics.json").write_text(
        json.dumps(test_metrics, indent=2, default=_json_default) + "\n", encoding="utf-8"
    )

    artifact = {
        "model": forest,
        "calibrator": calibrator,
        "features": FEATURE_COLUMNS,
        "sentinel": float(cfg["model"].get("sentinel", -999.0)),
        "thresholds": meta["thresholds"],
        "default_threshold": float(threshold),
        "model_version": run_dir.name,
        "train_rows": meta["train_rows"],
        "test_rows": int(test_rows),
        "metrics": test_metrics,
    }
    joblib.dump(artifact, run_dir / "model.joblib", compress=3)
    run_meta = {
        "run_dir": str(run_dir),
        "model_version": run_dir.name,
        "threshold": float(threshold),
        "train": meta,
        "test_rows": int(test_rows),
    }
    (run_dir / "run.json").write_text(
        json.dumps(run_meta, indent=2, default=_json_default) + "\n", encoding="utf-8"
    )
    print(f"[train] saved run to {run_dir}")
    return run_dir


def _evaluate(
    df: pd.DataFrame,
    forest: RandomForestClassifier,
    calibrator: IsotonicRegression | None,
    threshold: float,
    sentinel: float,
    dataset_label: str,
) -> dict[str, Any]:
    df = df.reset_index(drop=True)
    X, y = _xy(df, sentinel)
    raw = forest.predict_proba(X)[:, 1]
    p = _apply_calibration(raw, calibrator)
    metrics = _metrics_at(y, p, threshold)
    metrics["_y_true"] = y
    metrics["_p"] = p
    per_group = _per_group(df, p, threshold, dataset_label)
    return {"metrics": metrics, "per_group": per_group}


def train_command(
    cfg: dict[str, Any],
    *,
    split: str = "time",
    n_estimators: int | None = None,
    max_train_rows: int | None = None,
) -> Path:
    split_col = SPLIT_COLUMNS[split]
    df = load_frame(cfg)
    train_df = df[df[split_col] == "train"].copy()
    val_df = df[df[split_col] == "val"].copy()
    test_df = df[df[split_col] == "test"].copy()
    if train_df.empty or val_df.empty or test_df.empty:
        raise ValueError(
            f"Empty split for {split_col}: train={len(train_df)}, "
            f"val={len(val_df)}, test={len(test_df)}"
        )
    print(
        f"[train] split={split_col} train={len(train_df):,} "
        f"val={len(val_df):,} test={len(test_df):,}"
    )
    forest, calibrator, meta = fit_random_forest(
        cfg, train_df, val_df, n_estimators=n_estimators, max_train_rows=max_train_rows
    )
    threshold = _choose_threshold(cfg, meta["thresholds"])
    evaluation = _evaluate(
        test_df, forest, calibrator, threshold, float(cfg["model"].get("sentinel", -999.0)),
        f"combined_{split}",
    )
    return save_run(
        cfg,
        f"rf_{split}",
        forest,
        calibrator,
        meta,
        evaluation["metrics"],
        evaluation["per_group"],
        threshold,
        test_rows=len(test_df),
    )


def lodo_command(
    cfg: dict[str, Any],
    *,
    split: str = "time",
    n_estimators: int | None = None,
    max_train_rows: int | None = None,
) -> list[Path]:
    split_col = SPLIT_COLUMNS[split]
    names = list(enabled_datasets(cfg))
    if len(names) < 2:
        raise ValueError("LODO needs at least two enabled datasets")
    df = load_frame(cfg)
    run_dirs: list[Path] = []
    for target in names:
        sources = [name for name in names if name != target]
        source_df = df[df["dataset"].isin(sources)]
        target_df = df[(df["dataset"] == target) & (df[split_col] == "test")]
        if source_df.empty or target_df.empty:
            print(f"[lodo] skipping {target}: empty source or target")
            continue
        # Use source train + test for fitting and source val for calibration.
        source_train = source_df[source_df[split_col].isin(["train", "test"])].copy()
        source_val = source_df[source_df[split_col] == "val"].copy()
        if source_train.empty or source_val.empty:
            print(f"[lodo] skipping {target}: empty source train/val")
            continue
        print(
            f"[lodo] target={target} sources={sources} "
            f"train={len(source_train):,} val={len(source_val):,} test={len(target_df):,}"
        )
        forest, calibrator, meta = fit_random_forest(
            cfg, source_train, source_val, n_estimators=n_estimators, max_train_rows=max_train_rows
        )
        threshold = _choose_threshold(cfg, meta["thresholds"])
        evaluation = _evaluate(
            target_df,
            forest,
            calibrator,
            threshold,
            float(cfg["model"].get("sentinel", -999.0)),
            f"lodo_{'+'.join(sources)}_to_{target}",
        )
        run_dir = save_run(
            cfg,
            f"lodo_{'+'.join(sources)}_to_{target}",
            forest,
            calibrator,
            meta,
            evaluation["metrics"],
            evaluation["per_group"],
            threshold,
            test_rows=len(target_df),
        )
        run_dirs.append(run_dir)
    return run_dirs


def evaluate_artifact(
    cfg: dict[str, Any],
    model_path: str | Path,
    *,
    split: str = "time",
    dataset: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    artifact = joblib.load(model_path)
    split_col = SPLIT_COLUMNS[split]
    df = load_frame(cfg)
    mask = df[split_col] == "test"
    if dataset:
        mask &= df["dataset"] == dataset
    if date:
        mask &= df["date"].astype(str) == date
    test_df = df[mask].copy()
    if test_df.empty:
        raise ValueError("No rows selected for evaluation")
    evaluation = _evaluate(
        test_df,
        artifact["model"],
        artifact.get("calibrator"),
        float(artifact["default_threshold"]),
        float(artifact.get("sentinel", -999.0)),
        dataset or "combined",
    )
    output = {
        "model": str(model_path),
        "rows": len(test_df),
        "threshold": artifact["default_threshold"],
        "metrics": {k: v for k, v in evaluation["metrics"].items() if not k.startswith("_")},
        "per_group": evaluation["per_group"],
    }
    out_path = Path(model_path).parent / "eval_custom.json"
    out_path.write_text(json.dumps(output, indent=2, default=_json_default) + "\n", encoding="utf-8")
    print(json.dumps(output["metrics"], indent=2, default=_json_default))
    return output


def evaluate_thresholds(
    cfg: dict[str, Any],
    model_path: str | Path,
    *,
    split: str = "time",
    dataset: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    """Evaluate a saved artifact at every threshold stored during training.

    This separates the threshold selected on validation from its test-set
    consequences, which is important when the test distribution shifts.
    """
    artifact = joblib.load(model_path)
    split_col = SPLIT_COLUMNS[split]
    df = load_frame(cfg)
    mask = df[split_col] == "test"
    if dataset:
        mask &= df["dataset"] == dataset
    if date:
        mask &= df["date"].astype(str) == date
    test_df = df[mask].reset_index(drop=True)
    if test_df.empty:
        raise ValueError("No rows selected for evaluation")

    sentinel = float(artifact.get("sentinel", -999.0))
    X, y = _xy(test_df, sentinel)
    p = _apply_calibration(artifact["model"].predict_proba(X)[:, 1], artifact.get("calibrator"))

    points: dict[str, float] = {}
    for name, entry in (artifact.get("thresholds") or {}).items():
        points[name] = float(entry["threshold"] if isinstance(entry, dict) else entry)
    if not any(abs(value - 0.5) < 1e-12 for value in points.values()):
        points["fixed_0.5"] = 0.5

    results: dict[str, Any] = {}
    for name, threshold in points.items():
        by_dataset: dict[str, Any] = {}
        for dataset_name, group in test_df.groupby("dataset", observed=True):
            idx = group.index
            by_dataset[str(dataset_name)] = _metrics_at(y[idx], p[idx], threshold)
        results[name] = {
            "threshold": float(threshold),
            "overall": _metrics_at(y, p, threshold),
            "by_dataset": by_dataset,
        }

    output = {
        "model": str(model_path),
        "split": split_col,
        "rows": int(len(test_df)),
        "thresholds": results,
    }
    out_path = Path(model_path).parent / "eval_thresholds.json"
    out_path.write_text(json.dumps(output, indent=2, default=_json_default) + "\n", encoding="utf-8")
    print(json.dumps(
        {
            name: {
                "threshold": item["threshold"],
                "f1": item["overall"]["f1"],
                "fpr": item["overall"]["fpr"],
            }
            for name, item in results.items()
        },
        indent=2,
        default=_json_default,
    ))
    return output
