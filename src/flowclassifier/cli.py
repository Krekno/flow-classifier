"""Command line entry point.

Examples (run from the repository root):

    python -m src.flowclassifier.cli pipeline
    python -m src.flowclassifier.cli train --split time
    python -m src.flowclassifier.cli lodo --split day
    python -m src.flowclassifier.cli predict \
        --model runs/20260101-120000_rf_time/model.joblib \
        --input flows.csv --output scored.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import DEFAULT_CONFIG, load_config
from .adversarial import adversarial_validation
from .baselines import logistic_lodo
from .ingest import (
    audit,
    build_dataset,
    dedup,
    ingest,
    run_data_pipeline,
    verify_splits,
)
from .predict import FlowScorer, score_csv
from .report import summarize_runs
from .train import (
    evaluate_artifact,
    evaluate_thresholds,
    lodo_command,
    train_command,
)


def _config(args: argparse.Namespace) -> dict:
    return load_config(args.config)


def cmd_ingest(args: argparse.Namespace) -> None:
    print(json.dumps(ingest(_config(args), force=args.force), indent=2))


def cmd_audit(args: argparse.Namespace) -> None:
    audit(_config(args))


def cmd_dedup(args: argparse.Namespace) -> None:
    print(json.dumps(dedup(_config(args)), indent=2))


def cmd_build(args: argparse.Namespace) -> None:
    print(json.dumps(build_dataset(_config(args)), indent=2))


def cmd_pipeline(args: argparse.Namespace) -> None:
    print(json.dumps(run_data_pipeline(_config(args), force=args.force), indent=2))


def cmd_verify(args: argparse.Namespace) -> None:
    splits = ["time", "day"] if args.split == "both" else [args.split]
    for split in splits:
        verify_splits(_config(args), split=split)


def cmd_adversarial(args: argparse.Namespace) -> None:
    adversarial_validation(
        _config(args), per_dataset=args.per_dataset, n_estimators=args.trees
    )


def cmd_baseline(args: argparse.Namespace) -> None:
    logistic_lodo(_config(args), max_source_rows=args.max_source_rows, split=args.split)


def cmd_report(args: argparse.Namespace) -> None:
    summarize_runs(_config(args))


def cmd_train(args: argparse.Namespace) -> None:
    train_command(
        _config(args),
        split=args.split,
        n_estimators=args.trees,
        max_train_rows=args.max_train_rows,
    )


def cmd_lodo(args: argparse.Namespace) -> None:
    lodo_command(
        _config(args),
        split=args.split,
        n_estimators=args.trees,
        max_train_rows=args.max_train_rows,
    )


def cmd_evaluate(args: argparse.Namespace) -> None:
    evaluate_artifact(
        _config(args),
        args.model,
        split=args.split,
        dataset=args.dataset,
        date=args.date,
    )


def cmd_thresholds(args: argparse.Namespace) -> None:
    evaluate_thresholds(
        _config(args),
        args.model,
        split=args.split,
        dataset=args.dataset,
        date=args.date,
    )


def cmd_predict(args: argparse.Namespace) -> None:
    if args.json:
        scorer = FlowScorer(args.model)
        record = json.loads(Path(args.input).read_text(encoding="utf-8"))
        print(json.dumps(scorer.score_one(record), indent=2))
        return
    score_csv(args.model, args.input, args.output)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="YAML config path")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="Read raw CSVs and write cleaned parquet")
    p.add_argument("--force", action="store_true", help="Overwrite existing parquet")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("audit", help="Write data-quality report")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("dedup", help="Drop exact duplicate feature rows")
    p.set_defaults(func=cmd_dedup)

    p = sub.add_parser("build", help="Combine datasets and assign splits")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("pipeline", help="ingest -> audit -> dedup -> build -> audit")
    p.add_argument("--force", action="store_true", help="Overwrite existing cleaned parquet")
    p.set_defaults(func=cmd_pipeline)

    p = sub.add_parser("verify", help="Assert that splits share no feature-identical rows")
    p.add_argument("--split", choices=["time", "day", "both"], default="both")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("adversarial", help="Predict dataset origin from flow features")
    p.add_argument("--per-dataset", type=int, default=100_000)
    p.add_argument("--trees", type=int, default=100)
    p.set_defaults(func=cmd_adversarial)

    p = sub.add_parser("baseline", help="Logistic-regression LODO baseline")
    p.add_argument("--split", choices=["time", "day"], default="day")
    p.add_argument("--max-source-rows", type=int, default=150_000)
    p.set_defaults(func=cmd_baseline)

    p = sub.add_parser("report", help="Write reports/summary.md from saved runs")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("train", help="Train the combined Random Forest")
    p.add_argument("--split", choices=["time", "day"], default="time")
    p.add_argument("--trees", type=int, default=None, help="Override n_estimators")
    p.add_argument("--max-train-rows", type=int, default=None, help="Limit training rows")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("lodo", help="Leave-one-dataset-out evaluation")
    p.add_argument("--split", choices=["time", "day"], default="day")
    p.add_argument("--trees", type=int, default=None, help="Override n_estimators")
    p.add_argument("--max-train-rows", type=int, default=None, help="Limit training rows")
    p.set_defaults(func=cmd_lodo)

    p = sub.add_parser("evaluate", help="Evaluate a saved artifact on a split/date")
    p.add_argument("--model", required=True)
    p.add_argument("--split", choices=["time", "day"], default="time")
    p.add_argument("--dataset", default=None)
    p.add_argument("--date", default=None)
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("thresholds", help="Evaluate a saved artifact at all stored thresholds")
    p.add_argument("--model", required=True)
    p.add_argument("--split", choices=["time", "day"], default="time")
    p.add_argument("--dataset", default=None)
    p.add_argument("--date", default=None)
    p.set_defaults(func=cmd_thresholds)

    p = sub.add_parser("predict", help="Score a CSV of flow records")
    p.add_argument("--model", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output", default=None)
    p.add_argument("--json", action="store_true", help="Input is a single JSON record")
    p.set_defaults(func=cmd_predict)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
