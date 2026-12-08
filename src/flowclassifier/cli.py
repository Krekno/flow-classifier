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
from .efc_experiment import run_efc_experiment
from .external_eval import evaluate_external
from .ingest import (
    audit,
    build_dataset,
    dedup,
    ingest,
    run_data_pipeline,
    sample_external,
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


def cmd_sample_external(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            sample_external(
                _config(args),
                name=args.name,
                pattern=args.glob,
                per_file_rows=args.per_file,
                output=args.out,
                timestamp_format=args.timestamp_format,
                seed=args.seed,
                force=args.force,
            ),
            indent=2,
        )
    )


def cmd_eval_external(args: argparse.Namespace) -> None:
    evaluate_external(
        _config(args),
        data_path=args.data,
        model_paths=args.models,
        out_dir=args.out,
        chunk_rows=args.chunk_rows,
    )


def cmd_efc(args: argparse.Namespace) -> None:
    results = run_efc_experiment(
        _config(args),
        split=args.split,
        max_train_benign=args.max_train_benign,
        max_eval_rows=args.max_eval_rows,
        n_bins=args.n_bins,
        cutoff_quantile=args.cutoff_quantile,
        target_fpr=args.target_fpr,
        external=None if args.no_external else args.external,
        max_external_rows=args.max_external_rows,
        rf_model=args.rf_model,
        data_path=args.data,
        out_dir=args.out,
        report_dir=args.report_dir,
        seed=args.seed,
        train_datasets=args.train_datasets,
        eval_datasets=args.eval_datasets,
        train_dates=args.train_dates,
        val_dates=args.val_dates,
        test_dates=args.test_dates,
        val_frac=args.val_frac,
        include_train_date_attacks=args.include_train_attacks,
    )
    print(json.dumps(results["test"]["at_threshold"], indent=2, default=str))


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

    p = sub.add_parser("report", help="Write reports/rf-summary/summary.md from saved runs")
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

    p = sub.add_parser("sample-external", help="Build a fixed-size sample of an external dataset")
    p.add_argument("--name", default="cic-ids-2018")
    p.add_argument("--glob", default="data/raw/cse-cic-ids-2018/*.csv")
    p.add_argument("--per-file", type=int, default=400_000)
    p.add_argument("--out", default="cic-ids-2018-4m.parquet")
    p.add_argument("--timestamp-format", default=None)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_sample_external)

    p = sub.add_parser("eval-external", help="Score saved artifacts on an external sample")
    p.add_argument("--data", required=True)
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--out", default="reports/external-2018")
    p.add_argument("--chunk-rows", type=int, default=400_000)
    p.set_defaults(func=cmd_eval_external)

    p = sub.add_parser("efc", help="Energy-based Flow Classifier experiment (benign-only)")
    p.add_argument("--split", choices=["time", "day"], default="time")
    p.add_argument("--max-train-benign", type=int, default=100_000)
    p.add_argument("--max-eval-rows", type=int, default=200_000, help="Cap rows per dataset")
    p.add_argument("--n-bins", type=int, default=20)
    p.add_argument("--cutoff-quantile", type=float, default=0.99)
    p.add_argument("--target-fpr", type=float, default=0.01)
    p.add_argument("--external", default="data/processed/cic-ids-2018-4m.parquet")
    p.add_argument("--no-external", action="store_true")
    p.add_argument("--max-external-rows", type=int, default=400_000)
    p.add_argument("--rf-model", default=None, help="Optional RF artifact for head-to-head")
    p.add_argument("--data", default=None, help="Override the processed dataset parquet")
    p.add_argument("--out", default="experiments/efc")
    p.add_argument("--report-dir", default="reports/efc")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--train-datasets",
        nargs="+",
        default=None,
        help="Restrict benign fitting to these datasets (LODO source)",
    )
    p.add_argument(
        "--eval-datasets",
        nargs="+",
        default=None,
        help="Restrict test rows to these datasets (LODO target)",
    )
    p.add_argument(
        "--train-dates",
        nargs="+",
        default=None,
        help="ISO dates whose benign flows are fitted (date-window mode)",
    )
    p.add_argument(
        "--val-dates",
        nargs="+",
        default=None,
        help="ISO dates used for threshold calibration",
    )
    p.add_argument(
        "--test-dates",
        nargs="+",
        default=None,
        help="ISO dates used for test rows",
    )
    p.add_argument(
        "--val-frac",
        type=float,
        default=0.15,
        help="Benign holdout fraction from the train dates (0 = in-sample)",
    )
    p.add_argument(
        "--include-train-attacks",
        action="store_true",
        help="Add attack rows from the train dates to the test set",
    )
    p.set_defaults(func=cmd_efc)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
