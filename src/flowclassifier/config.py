"""Configuration loading and path helpers."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "default.yaml"


def _resolve(path: str | Path, root: Path = ROOT) -> Path:
    path = Path(path)
    return path if path.is_absolute() else root / path


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path) if path else DEFAULT_CONFIG
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as handle:
        cfg: dict[str, Any] = yaml.safe_load(handle)

    cfg["_root"] = str(ROOT)
    cfg["_config_path"] = str(config_path)

    paths = cfg.setdefault("paths", {})
    paths["raw"] = str(_resolve(paths.get("raw", "data/raw")))
    paths["processed"] = str(_resolve(paths.get("processed", "data/processed")))
    paths["runs"] = str(_resolve(paths.get("runs", "runs")))

    for dataset in cfg.get("datasets", {}).values():
        if "glob" in dataset:
            dataset["glob"] = str(_resolve(dataset["glob"]))

    return cfg


def ensure_directories(cfg: dict[str, Any]) -> dict[str, Path]:
    processed = Path(cfg["paths"]["processed"])
    runs = Path(cfg["paths"]["runs"])
    directories = {
        "processed": processed,
        "clean": processed / "clean",
        "dedup": processed / "dedup",
        "runs": runs,
    }
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)
    return directories


def enabled_datasets(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        name: dataset
        for name, dataset in cfg.get("datasets", {}).items()
        if dataset.get("enabled", True)
    }


def dataset_split_dates(cfg: dict[str, Any], name: str) -> tuple[str | None, str | None]:
    dataset = cfg.get("datasets", {}).get(name, {})
    split = dataset.get("split_day") or {}
    return split.get("val_date"), split.get("test_date")
