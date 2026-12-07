"""Plot feature association by attack type for every dataset.

Unlike ``plot_feature_label_correlation.py``, which uses the binary
benign/malicious label, this analysis compares each attack family with benign
traffic separately.  That isolates the family signature (e.g. DoS versus
Exploits) and makes cross-dataset comparisons meaningful.

Run from the repository root:

    python scripts/plot_attack_type_correlation.py

Outputs:

    reports/attack-type/attack-type-correlation.csv
    reports/attack-type/attack-type-correlation.md
    reports/attack-type/attack-type-label-map.csv
    reports/attack-type/figures/*.png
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.flowclassifier.feature_label import (  # noqa: E402
    AttackTypeResult,
    attack_type_stats,
    canonical_attack_type,
    load_sample,
    write_csv,
)

DATASETS = {
    "cic-ids-2017": ("2017", "CIC-IDS2017"),
    "cic-unsw-nb15": ("unsw", "CIC-UNSW-NB15"),
    "cic-ids-2018": ("2018", "CSE-CIC-IDS2018"),
}
POSITIVE = "#b2182b"
NEGATIVE = "#2166ac"


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[figure] {path}")


def _top_feature_order(stats: pd.DataFrame, top_n: int = 25) -> list[str]:
    ranked = (
        stats.groupby("feature")["rank_biserial"]
        .apply(lambda values: values.abs().max())
        .sort_values(ascending=False)
    )
    return list(ranked.head(top_n).index)


def plot_signature_heatmap(
    stats: pd.DataFrame,
    counts: pd.DataFrame,
    dataset_label: str,
    output: Path,
    *,
    top_features: int = 25,
) -> None:
    features = _top_feature_order(stats, top_features)
    family_order = counts.loc[counts["included"], "attack_type"].tolist()
    table = (
        stats[stats["attack_type"].isin(family_order)]
        .pivot_table(
            index="attack_type",
            columns="feature",
            values="rank_biserial",
            aggfunc="first",
        )
        .reindex(index=family_order, columns=features)
    )

    cmap = plt.get_cmap("RdBu_r").copy()
    cmap.set_bad("#d9d9d9")
    fig, ax = plt.subplots(
        figsize=(max(10, 0.48 * len(features)), max(5.5, 0.5 * len(family_order)))
    )
    image = ax.imshow(
        np.ma.masked_invalid(table.to_numpy(dtype=float)),
        aspect="auto",
        cmap=cmap,
        vmin=-1.0,
        vmax=1.0,
        interpolation="nearest",
    )
    ax.set_xticks(np.arange(len(features)))
    ax.set_xticklabels(features, rotation=55, ha="right", fontsize=7)
    ax.set_yticks(np.arange(len(family_order)))
    ax.set_yticklabels(family_order, fontsize=8)
    ax.set_title(
        f"{dataset_label}: attack-family feature signatures\n"
        "rank-biserial correlation vs benign (2·AUC−1)",
        fontsize=12,
    )

    values = table.to_numpy(dtype=float)
    for row in range(values.shape[0]):
        for column in range(values.shape[1]):
            value = values[row, column]
            if np.isfinite(value):
                color = "white" if abs(value) >= 0.55 else "black"
                ax.text(
                    column,
                    row,
                    f"{value:+.2f}",
                    ha="center",
                    va="center",
                    fontsize=6,
                    color=color,
                )

    colorbar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
    colorbar.set_label("rank-biserial", fontsize=8)
    fig.tight_layout()
    _save(fig, output)


def _shared_types(stats: pd.DataFrame) -> list[str]:
    counts = stats.groupby("attack_type")["dataset"].nunique()
    return sorted(counts[counts >= 2].index)


def _shared_feature_order(
    stats: pd.DataFrame,
    attack_type: str,
    *,
    top_per_dataset: int = 8,
    top_n: int = 15,
) -> list[str]:
    subset = stats[stats["attack_type"] == attack_type]
    selected: set[str] = set()
    for _, group in subset.groupby("dataset"):
        ranked = group.reindex(
            group["rank_biserial"].abs().sort_values(ascending=False).index
        )
        selected.update(ranked.head(top_per_dataset)["feature"])
    ranked_features = (
        subset[subset["feature"].isin(selected)]
        .groupby("feature")["rank_biserial"]
        .apply(lambda values: values.abs().max())
        .sort_values(ascending=False)
    )
    return list(ranked_features.head(top_n).index)


def plot_shared_heatmap(
    stats: pd.DataFrame,
    attack_type: str,
    output: Path,
) -> None:
    subset = stats[stats["attack_type"] == attack_type]
    features = _shared_feature_order(subset, attack_type)
    datasets = sorted(subset["dataset"].unique())
    table = (
        subset[subset["feature"].isin(features)]
        .pivot_table(
            index="feature",
            columns="dataset",
            values="rank_biserial",
            aggfunc="first",
        )
        .reindex(index=features, columns=datasets)
    )

    cmap = plt.get_cmap("RdBu_r").copy()
    cmap.set_bad("#d9d9d9")
    fig, ax = plt.subplots(figsize=(max(6, 2.4 * len(datasets)), max(7, 0.42 * len(features))))
    image = ax.imshow(
        np.ma.masked_invalid(table.to_numpy(dtype=float)),
        aspect="auto",
        cmap=cmap,
        vmin=-1.0,
        vmax=1.0,
        interpolation="nearest",
    )
    ax.set_xticks(np.arange(len(datasets)))
    ax.set_xticklabels(datasets, rotation=0, fontsize=9)
    ax.set_yticks(np.arange(len(features)))
    ax.set_yticklabels(features, fontsize=7)
    ax.set_title(
        f"{attack_type}: feature association vs benign by dataset\n"
        "rank-biserial correlation (2·AUC−1)",
        fontsize=12,
    )

    values = table.to_numpy(dtype=float)
    for row in range(values.shape[0]):
        for column in range(values.shape[1]):
            value = values[row, column]
            if np.isfinite(value):
                color = "white" if abs(value) >= 0.55 else "black"
                ax.text(
                    column,
                    row,
                    f"{value:+.2f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color=color,
                )
    colorbar = fig.colorbar(image, ax=ax, fraction=0.04, pad=0.02)
    colorbar.set_label("rank-biserial", fontsize=8)
    fig.tight_layout()
    _save(fig, output)


def _safe_name(value: str) -> str:
    return (
        value.lower()
        .replace(" ", "_")
        .replace("/", "_")
        .replace("-", "_")
    )


def _shared_comparison_table(
    stats: pd.DataFrame,
    attack_type: str,
    *,
    top_n: int = 12,
) -> tuple[list[str], list[list[str]]] | None:
    subset = stats[stats["attack_type"] == attack_type]
    datasets = sorted(subset["dataset"].unique())
    if len(datasets) < 2:
        return None
    features = _shared_feature_order(subset, attack_type, top_n=top_n)
    table = (
        subset[subset["feature"].isin(features)]
        .pivot_table(
            index="feature",
            columns="dataset",
            values="rank_biserial",
            aggfunc="first",
        )
        .reindex(index=features, columns=datasets)
    )
    headers = ["Feature", *datasets, "Delta"]
    rows: list[list[str]] = []
    for feature, row in table.iterrows():
        values = row.dropna()
        delta = float(values.max() - values.min()) if len(values) >= 2 else np.nan
        rows.append(
            [
                str(feature),
                *[("" if pd.isna(row[d]) else f"{row[d]:+.3f}") for d in datasets],
                "" if pd.isna(delta) else f"{delta:.3f}",
            ]
        )
    return headers, rows


def _top_features_table(
    stats: pd.DataFrame,
    attack_type: str,
    *,
    top_n: int = 5,
) -> list[list[str]]:
    subset = stats[stats["attack_type"] == attack_type]
    ranked = subset.reindex(
        subset["rank_biserial"].abs().sort_values(ascending=False).index
    ).head(top_n)
    return [
        [str(row["feature"]), f"{row['rank_biserial']:+.3f}"]
        for _, row in ranked.iterrows()
    ]


def _key_findings(all_stats: pd.DataFrame) -> list[str]:
    findings: list[str] = []
    for attack_type in _shared_types(all_stats):
        subset = all_stats[all_stats["attack_type"] == attack_type]
        pivot = subset.pivot_table(
            index="feature",
            columns="dataset",
            values="rank_biserial",
            aggfunc="first",
        ).dropna()
        if pivot.empty:
            continue
        stable_mask = (pivot > 0.10).all(axis=1) | (pivot < -0.10).all(axis=1)
        reversal_mask = (pivot.max(axis=1) > 0.20) & (pivot.min(axis=1) < -0.20)
        parts: list[str] = []
        if stable_mask.any():
            stable = pivot[stable_mask]
            stable = stable.reindex(
                stable.abs().min(axis=1).sort_values(ascending=False).index
            )
            feature = stable.index[0]
            values = ", ".join(
                f"{dataset} {stable.loc[feature, dataset]:+.2f}"
                for dataset in stable.columns
            )
            parts.append(f"stable signal `{feature}` ({values})")
        if reversal_mask.any():
            reversals = pivot[reversal_mask]
            reversals = reversals.reindex(
                (reversals.max(axis=1) - reversals.min(axis=1))
                .sort_values(ascending=False)
                .index
            )
            feature = reversals.index[0]
            values = ", ".join(
                f"{dataset} {reversals.loc[feature, dataset]:+.2f}"
                for dataset in reversals.columns
            )
            parts.append(f"largest reversal `{feature}` ({values})")
        if parts:
            findings.append(f"- **{attack_type}**: " + "; ".join(parts) + ".")
    return findings


def write_report(
    all_stats: pd.DataFrame,
    results: dict[str, AttackTypeResult],
    path: Path,
    *,
    figure_dir: Path,
    sample_rows: dict[str, int],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Feature association by attack type",
        "",
        "Each attack family is compared with benign traffic only. The effect size",
        "is the rank-biserial correlation (`2·AUC−1`); positive means larger",
        "feature values are associated with that attack family. `-999` is treated",
        "as missing. Families below the minimum sample size are excluded.",
        "",
        "## Samples",
        "",
    ]

    sample_table = []
    for key, result in results.items():
        counts = result.counts
        included = counts[counts["included"]]["attack_type"].tolist()
        skipped = result.skipped["attack_type"].tolist()
        sample_table.append(
            [
                key,
                f"{sample_rows[key]:,}",
                f"{int(counts['n_benign'].iloc[0]):,}",
                ", ".join(included) if included else "—",
                ", ".join(skipped) if skipped else "—",
            ]
        )
    lines += [
        markdown_table(
            ["Dataset", "Sampled rows", "Benign sample", "Included families", "Skipped families"],
            sample_table,
        ),
        "",
        "## Family counts",
        "",
    ]

    count_rows = []
    for key, result in results.items():
        for _, row in result.counts.iterrows():
            count_rows.append(
                [
                    key,
                    str(row["attack_type"]),
                    f"{int(row['n']):,}",
                    "yes" if bool(row["included"]) else "no",
                ]
            )
    lines += [
        markdown_table(["Dataset", "Attack type", "Attacks", "Included"], count_rows),
        "",
        "## Key findings",
        "",
    ]
    findings = _key_findings(all_stats)
    lines += findings if findings else ["No family appears in more than one dataset."]
    lines += [
        "",
        "## Top features per family",
        "",
    ]

    for key, result in results.items():
        stats = result.stats
        if stats.empty:
            continue
        lines += [f"### {key}", ""]
        families = result.counts[result.counts["included"]]["attack_type"].tolist()
        for family in families:
            rows = _top_features_table(stats, family)
            if not rows:
                continue
            lines += [
                f"**{family}**",
                "",
                markdown_table(["Feature", "Rank-biserial"], rows),
                "",
            ]

    shared = _shared_types(all_stats)
    lines += ["## Shared attack types", ""]
    if shared:
        lines.append(
            "Families present in at least two datasets, with the features that"
            " change most across captures."
        )
        lines.append("")
        for attack_type in shared:
            prepared = _shared_comparison_table(all_stats, attack_type)
            if prepared is None:
                continue
            headers, rows = prepared
            lines += [
                f"### {attack_type}",
                "",
                markdown_table(headers, rows),
                "",
            ]
    else:
        lines += ["No attack family appears in more than one dataset.", ""]

    lines += [
        "## Figures",
        "",
        f"- Per-dataset family heatmaps: `{figure_dir.as_posix()}/signature_<dataset>.png`",
        f"- Shared-family heatmaps: `{figure_dir.as_posix()}/shared_<family>.png`",
        "",
        "## Reading notes",
        "",
        "- Family-vs-benign correlation describes the signature of that family; it",
        "  does not measure how well the family is separated from other attacks.",
        "- Attack families differ in size, capture conditions and sub-variants.",
        "  The canonical family mapping is in `reports/attack-type/attack-type-label-map.csv`.",
        "- A feature can correlate strongly with a family in one dataset and with",
        "  the opposite sign in another; that is the signature of conditional",
        "  shift (different attack mix or capture environment), not a bug.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/processed/dataset.parquet")
    parser.add_argument("--external", default="data/processed/cic-ids-2018-4m.parquet")
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=sorted(DATASETS),
        default=list(DATASETS),
    )
    parser.add_argument("--max-rows", type=int, default=500_000)
    parser.add_argument("--max-benign", type=int, default=200_000)
    parser.add_argument("--max-attacks-per-type", type=int, default=100_000)
    parser.add_argument("--min-attacks", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default="reports/attack-type/figures")
    parser.add_argument("--report", default="reports/attack-type/attack-type-correlation.md")
    parser.add_argument("--csv", default="reports/attack-type/attack-type-correlation.csv")
    parser.add_argument(
        "--label-map", default="reports/attack-type/attack-type-label-map.csv"
    )
    args = parser.parse_args()

    data_path = Path(args.data)
    external_path = Path(args.external)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, AttackTypeResult] = {}
    sample_rows: dict[str, int] = {}
    label_maps: list[pd.DataFrame] = []

    for dataset in args.datasets:
        key, label = DATASETS[dataset]
        path = external_path if dataset == "cic-ids-2018" else data_path
        if not path.exists():
            print(f"[skip] {dataset}: {path} not found")
            continue
        print(f"[load] {dataset}: up to {args.max_rows:,} rows from {path}")
        frame = load_sample(path, dataset, max_rows=args.max_rows, seed=args.seed)
        result = attack_type_stats(
            frame,
            min_attacks=args.min_attacks,
            max_benign=args.max_benign,
            max_attacks_per_type=args.max_attacks_per_type,
            seed=args.seed,
        )
        for table in (result.stats, result.counts, result.skipped):
            if "dataset" in table.columns:
                table["dataset"] = table["dataset"].replace({dataset: label})
        results[label] = result
        sample_rows[label] = len(frame)
        labels = (
            frame.assign(attack_type=frame["original_label"].map(canonical_attack_type))
            .groupby(["original_label", "attack_type"], dropna=False)
            .size()
            .reset_index(name="n")
        )
        labels.insert(0, "dataset", label)
        label_maps.append(labels)

    if not results:
        print("No datasets loaded", file=sys.stderr)
        return 1

    all_stats = pd.concat(
        [result.stats for result in results.values()], ignore_index=True
    )
    write_csv(all_stats, args.csv)
    print(f"[csv] {args.csv}")

    label_map = pd.concat(label_maps, ignore_index=True).sort_values(
        ["dataset", "n"], ascending=[True, False]
    )
    write_csv(label_map, args.label_map)
    print(f"[label-map] {args.label_map}")

    write_report(
        all_stats,
        results,
        Path(args.report),
        figure_dir=output_dir,
        sample_rows=sample_rows,
    )
    print(f"[report] {args.report}")

    for label, result in results.items():
        plot_signature_heatmap(
            result.stats,
            result.counts,
            label,
            output_dir / f"signature_{label}.png",
        )

    for attack_type in _shared_types(all_stats):
        plot_shared_heatmap(
            all_stats,
            attack_type,
            output_dir / f"shared_{_safe_name(attack_type)}.png",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
