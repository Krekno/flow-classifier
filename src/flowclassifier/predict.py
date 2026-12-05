"""Real-time / batch scoring interface for a trained flow model."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .schema import FEATURE_COLUMNS, prepare_features


class FlowScorer:
    """Load a persisted RF artifact and score flow records.

    The input may use the raw CICFlowMeter column names or the canonical names
    from :mod:`flowclassifier.schema`.
    """

    def __init__(self, artifact_path: str | Path):
        self.artifact_path = Path(artifact_path)
        artifact = joblib.load(self.artifact_path)
        self.model = artifact["model"]
        self.calibrator = artifact.get("calibrator")
        self.features: list[str] = artifact.get("features", FEATURE_COLUMNS)
        self.sentinel = float(artifact.get("sentinel", -999.0))
        self.threshold = float(artifact["default_threshold"])
        self.model_version = artifact.get("model_version", self.artifact_path.parent.name)
        self.thresholds = artifact.get("thresholds", {})

    def _probabilities(self, frame: pd.DataFrame) -> np.ndarray:
        X = prepare_features(frame, sentinel=self.sentinel, feature_columns=self.features)
        probabilities = self.model.predict_proba(X)[:, 1]
        if self.calibrator is not None:
            probabilities = np.clip(self.calibrator.predict(probabilities), 0.0, 1.0)
        return probabilities

    def score_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        probabilities = self._probabilities(frame)
        out = frame.copy()
        out["attack_probability"] = probabilities
        out["attack_label"] = (probabilities >= self.threshold).astype(np.int8)
        return out

    def score_one(self, record: dict[str, Any]) -> dict[str, Any]:
        frame = pd.DataFrame([record])
        probability = float(self._probabilities(frame)[0])
        return {
            "attack_probability": probability,
            "attack_label": int(probability >= self.threshold),
            "threshold": self.threshold,
            "model_version": self.model_version,
        }

    def score_event(
        self,
        record: dict[str, Any],
        *,
        flow_id: str | None = None,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        """Return the JSON event contract used by the fusion layer."""
        result = self.score_one(record)
        return {
            "flow_id": flow_id if flow_id is not None else record.get("flow_id"),
            "timestamp": timestamp if timestamp is not None else record.get("timestamp"),
            "flow_attack_probability": result["attack_probability"],
            "flow_label": result["attack_label"],
            "flow_threshold": result["threshold"],
            "flow_model_version": result["model_version"],
        }

    def metadata(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "features": self.features,
            "sentinel": self.sentinel,
            "threshold": self.threshold,
            "thresholds": self.thresholds,
            "artifact_path": str(self.artifact_path),
        }


def score_csv(
    model_path: str | Path,
    input_path: str | Path,
    output_path: str | Path,
    *,
    chunksize: int = 250_000,
) -> Path:
    """Score a large CSV in chunks without loading it all into memory."""
    scorer = FlowScorer(model_path)
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    first = True
    for chunk in pd.read_csv(input_path, chunksize=chunksize, low_memory=False):
        scored = scorer.score_frame(chunk)
        scored.to_csv(output_path, mode="w" if first else "a", header=first, index=False)
        first = False
    print(f"[predict] wrote {output_path}")
    return output_path
