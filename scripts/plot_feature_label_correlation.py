"""Plot feature-to-malicious-label correlation for every dataset.

Run from the repository root:

    python scripts/plot_feature_label_correlation.py

Outputs:

    reports/feature-label/feature-label-correlation.csv
    reports/feature-label/feature-label-correlation.md
    reports/feature-label/figures/*.png
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.flowclassifier.feature_label import (  # noqa: E402
    DatasetInfo,
    compare_feature_label_stats,
    dataset_info,
    feature_label_stats,
    load_sample,
    write_csv,
    write_markdown_report,
)

DATASETS = {
    "cic-ids-2017": ("2017", "CIC-IDS2017"),
    "cic-unsw-nb15": ("unsw", "CIC-UNSW-NB15"),
    "cic-ids-2018": ("2018", "CSE-CIC-IDS2018"),
}
POSITIVE = "#b2182b"
NEGATIVE = "#2166ac"
NEUTRAL = "#777777"


def _save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[figure] {path}")


def plot_dataset_bars(
    comparison: pd.DataFrame,
    info: DatasetInfo,
    output: Path,
) -> None:
    column = f"rank_biserial_{info.key}"
    if column not in comparison.columns:
        return
    table = comparison.dropna(subset=[column]).sort_values(column, ascending=True)
    values = table[column].to_numpy()
    colors = np.where(values >= 0, POSITIVE, NEGATIVE)

    fig, ax = plt.subplots(figsize=(14, 16))
    ax.barh(np.arange(len(table)), values, color=colors, height=0.78)
    ax.set_yticks(np.arange(len(table)))
    ax.set_yticklabels(table["feature"], fontsize=7)
    ax.axvline(0.0, color="black", linewidth=0.8)
    ax.set_xlim(-1.0, 1.0)
    ax.set_xlabel("Rank-biserial correlation with malicious label  (2·AUC−1)")
    ax.set_title(
        f"{info.label}: feature association with malicious label\n"
        f"n={info.rows:,}, malicious={info.attacks:,} ({info.prevalence:.2%})",
        fontsize=13,
    )
    ax.grid(axis="x", alpha=0.25)
    ax.invert_yaxis()
    fig.tight_layout()
    _save(fig, output)


def plot_heatmap(
    comparison: pd.DataFrame,
    infos: list[DatasetInfo],
    output: Path,
) -> None:
    keys = [info.key for info in infos]
    columns = [f"rank_biserial_{key}" for key in keys]
    if not all(column in comparison.columns for column in columns):
        return

    table = comparison.dropna(subset=columns).copy()
    sort_column = columns[0] if columns[0] in table.columns else columns[-1]
    table = table.sort_values(sort_column, ascending=False)
    matrix = table[columns].to_numpy(dtype=float)

    cmap = plt.get_cmap("RdBu_r").copy()
    cmap.set_bad("#d9d9d9")

    fig, ax = plt.subplots(figsize=(9, 22))
    image = ax.imshow(
        np.ma.masked_invalid(matrix),
        aspect="auto",
        cmap=cmap,
        vmin=-1.0,
        vmax=1.0,
        interpolation="nearest",
    )
    ax.set_xticks(np.arange(len(infos)))
    ax.set_xticklabels([info.label for info in infos], rotation=0, fontsize=9)
    ax.set_yticks(np.arange(len(table)))
    ax.set_yticklabels(table["feature"], fontsize=6)
    ax.set_title("Feature–malicious label correlation by dataset", fontsize=13)

    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            value = matrix[row, column]
            if np.isfinite(value):
                color = "white" if abs(value) >= 0.55 else "black"
                ax.text(
                    column,
                    row,
                    f"{value:+.2f}",
                    ha="center",
                    va="center",
                    fontsize=5.5,
                    color=color,
                )

    colorbar = fig.colorbar(image, ax=ax, fraction=0.035, pad=0.02)
    colorbar.set_label("rank-biserial (2·AUC−1)", fontsize=8)
    fig.tight_layout()
    _save(fig, output)


def _comparison_frame(
    comparison: pd.DataFrame,
    left: str,
    right: str,
) -> tuple[pd.DataFrame, str] | None:
    left_column = f"rank_biserial_{left}"
    right_column = f"rank_biserial_{right}"
    delta_column = f"delta_{right}_{left}"
    if not {left_column, right_column, delta_column} <= set(comparison.columns):
        return None
    table = comparison.dropna(subset=[left_column, right_column, delta_column]).copy()
    if table.empty:
        return None
    table = table.reindex(table[delta_column].abs().sort_values(ascending=False).index)
    return table, delta_column


def plot_dumbbell(
    comparison: pd.DataFrame,
    left: str,
    right: str,
    left_label: str,
    right_label: str,
    output: Path,
    *,
    top_n: int = 25,
) -> None:
    prepared = _comparison_frame(comparison, left, right)
    if prepared is None:
        return
    table, delta_column = prepared
    table = table.head(top_n).iloc[::-1]
    left_column = f"rank_biserial_{left}"
    right_column = f"rank_biserial_{right}"

    fig, ax = plt.subplots(figsize=(11, 9))
    y = np.arange(len(table))
    ax.hlines(
        y,
        table[left_column],
        table[right_column],
        color="#bdbdbd",
        linewidth=2.0,
        zorder=1,
    )
    ax.scatter(
        table[left_column],
        y,
        color=NEUTRAL,
        s=55,
        label=left_label,
        zorder=2,
    )
    ax.scatter(
        table[right_column],
        y,
        color=POSITIVE,
        s=55,
        label=right_label,
        zorder=3,
    )
    ax.axvline(0.0, color="black", linewidth=0.8)
    ax.set_yticks(y)
    ax.set_yticklabels(table["feature"], fontsize=8)
    ax.set_xlim(-1.0, 1.0)
    ax.set_xlabel("Rank-biserial correlation with malicious label  (2·AUC−1)")
    ax.set_title(
        f"Largest correlation changes: {left_label} vs {right_label}\n"
        "features are ordered by absolute change",
        fontsize=12,
    )
    ax.grid(axis="x", alpha=0.25)
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    _save(fig, output)


def plot_scatter(
    comparison: pd.DataFrame,
    left: str,
    right: str,
    left_label: str,
    right_label: str,
    output: Path,
    *,
    top_n: int = 6,
) -> None:
    prepared = _comparison_frame(comparison, left, right)
    if prepared is None:
        return
    table, delta_column = prepared
    left_column = f"rank_biserial_{left}"
    right_column = f"rank_biserial_{right}"
    flip_column = f"sign_flip_{left}_{right}"
    flips = (
        table[flip_column].fillna(False).to_numpy()
        if flip_column in table.columns
        else np.zeros(len(table), dtype=bool)
    )

    fig, ax = plt.subplots(figsize=(9, 9))
    ax.scatter(
        table[left_column],
        table[right_column],
        c=np.where(flips, POSITIVE, "#4c72b0"),
        s=55,
        alpha=0.9,
        edgecolor="white",
        linewidth=0.5,
    )
    ax.plot([-1, 1], [-1, 1], color="#999999", linestyle="--", linewidth=1.0)
    ax.axhline(0.0, color="black", linewidth=0.7)
    ax.axvline(0.0, color="black", linewidth=0.7)
    ax.set_xlim(-1.0, 1.0)
    ax.set_ylim(-1.0, 1.0)
    ax.set_xlabel(f"{left_label}: rank-biserial")
    ax.set_ylabel(f"{right_label}: rank-biserial")
    ax.set_title(
        f"Feature–label association: {left_label} vs {right_label}\n"
        "red points flip sign; dashed line is y = x",
        fontsize=12,
    )
    ax.grid(alpha=0.2)

    offsets = [(8, 4), (8, -8), (-8, 4), (-8, -8)]
    for index, (_, row) in enumerate(table.head(top_n).iterrows()):
        dx, dy = offsets[index % len(offsets)]
        ax.annotate(
            str(row["feature"]),
            (row[left_column], row[right_column]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=7,
            ha="left" if dx > 0 else "right",
        )
    fig.tight_layout()
    _save(fig, output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/dataset.parquet")
    parser.add_argument(
        "--external", default="data/processed/cic-ids-2018-4m.parquet"
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=sorted(DATASETS),
        default=list(DATASETS),
    )
    parser.add_argument("--max-rows", type=int, default=300_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default="reports/feature-label/figures")
    parser.add_argument(
        "--report", default="reports/feature-label/feature-label-correlation.md"
    )
    parser.add_argument(
        "--csv", default="reports/feature-label/feature-label-correlation.csv"
    )
    args = parser.parse_args()

    data_path = Path(args.data)
    external_path = Path(args.external)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    stats_by_dataset: dict[str, pd.DataFrame] = {}
    infos: list[DatasetInfo] = []

    for dataset in args.datasets:
        key, label = DATASETS[dataset]
        path = external_path if dataset == "cic-ids-2018" else data_path
        if not path.exists():
            print(f"[skip] {dataset}: {path} not found")
            continue
        print(f"[load] {dataset}: up to {args.max_rows:,} rows from {path}")
        frame = load_sample(
            path,
            dataset,
            max_rows=args.max_rows,
            seed=args.seed,
        )
        stats = feature_label_stats(frame)
        stats_by_dataset[key] = stats
        infos.append(dataset_info(key, label, frame))

    if not stats_by_dataset:
        print("No datasets loaded", file=sys.stderr)
        return 1

    comparison = compare_feature_label_stats(stats_by_dataset)
    write_csv(comparison, args.csv)
    print(f"[csv] {args.csv}")

    write_markdown_report(
        comparison,
        infos,
        args.report,
        figure_dir=output_dir.as_posix(),
    )
    print(f"[report] {args.report}")

    for info in infos:
        plot_dataset_bars(comparison, info, output_dir / f"corr_{info.key}.png")

    plot_heatmap(comparison, infos, output_dir / "corr_heatmap.png")

    pairs = [
        (left, right, left_label, right_label)
        for left, left_label in [(info.key, info.label) for info in infos]
        for right, right_label in [(info.key, info.label) for info in infos]
        if left != right
    ]
    # Keep one direction per pair, in dataset order.
    seen: set[tuple[str, str]] = set()
    for left, right, left_label, right_label in pairs:
        if (right, left) in seen:
            continue
        seen.add((left, right))
        plot_dumbbell(
            comparison,
            left,
            right,
            left_label,
            right_label,
            output_dir / f"dumbbell_{left}_vs_{right}.png",
        )
        plot_scatter(
            comparison,
            left,
            right,
            left_label,
            right_label,
            output_dir / f"scatter_{left}_vs_{right}.png",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
