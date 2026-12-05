"""Adversarial validation: can a model tell which dataset a flow came from?

If dataset origin is predictable from the 77 flow features, the two sources
have different feature distributions.  That is useful context for interpreting
cross-dataset (LODO) results: high AUC means domain shift, not necessarily
bad attack modelling.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split

from .config import ensure_directories
from .schema import FEATURE_COLUMNS, prepare_features


def adversarial_validation(
    cfg: dict[str, Any],
    *,
    per_dataset: int = 100_000,
    n_estimators: int = 100,
) -> dict[str, Any]:
    directories = ensure_directories(cfg)
    path = directories["processed"] / "dataset.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}. Run pipeline first.")

    frame = pd.read_parquet(path, columns=FEATURE_COLUMNS + ["dataset", "binary_label"])
    names = sorted(frame["dataset"].unique())
    if len(names) < 2:
        raise ValueError("Adversarial validation needs at least two datasets")

    rng = np.random.default_rng(int(cfg.get("seed", 42)))
    parts: list[pd.DataFrame] = []
    for index, name in enumerate(names):
        subset = frame[frame["dataset"] == name]
        if len(subset) > per_dataset:
            idx = rng.choice(len(subset), size=per_dataset, replace=False)
            subset = subset.iloc[idx]
        subset = subset.copy()
        subset["origin"] = index
        parts.append(subset)
    sample = pd.concat(parts, ignore_index=True)

    sentinel = float(cfg["model"].get("sentinel", -999.0))
    X = prepare_features(sample, sentinel=sentinel)
    y = sample["origin"].to_numpy(dtype=np.int8)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.3, random_state=int(cfg.get("seed", 42)), stratify=y
    )
    model = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=20,
        min_samples_leaf=20,
        max_features="sqrt",
        n_jobs=int(cfg["model"].get("n_jobs", -1)),
        random_state=int(cfg.get("seed", 42)),
        class_weight="balanced",
    )
    model.fit(X_train, y_train)
    probabilities = model.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= 0.5).astype(np.int8)

    importance = pd.DataFrame(
        {"feature": FEATURE_COLUMNS, "importance": model.feature_importances_}
    ).sort_values("importance", ascending=False)
    report = {
        "datasets": names,
        "rows": int(len(sample)),
        "rows_per_dataset": {name: int((sample["origin"] == i).sum()) for i, name in enumerate(names)},
        "roc_auc": float(roc_auc_score(y_test, probabilities)),
        "accuracy": float(accuracy_score(y_test, predictions)),
        "top_features": importance.head(20).to_dict(orient="records"),
    }
    out = directories["processed"] / "adversarial.json"
    out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    importance.to_csv(directories["processed"] / "adversarial_importance.csv", index=False)
    print(
        f"[adversarial] origin ROC-AUC={report['roc_auc']:.4f} "
        f"accuracy={report['accuracy']:.4f} -> {out}"
    )
    return report
