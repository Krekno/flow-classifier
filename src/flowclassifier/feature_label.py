"""Feature-to-malicious-label correlation diagnostics.

The functions here are deliberately independent of the model: they measure how
strongly each flow feature separates benign from malicious traffic in a single
dataset, and how that relationship changes across datasets.  The primary effect
size is the rank-biserial correlation ``2 * AUC - 1``; Spearman's rho is kept as
a conventional cross-check.

A flow feature is treated as missing when it is non-finite or equal to the
training sentinel ``-999.0``.  Missingness is reported separately so a feature
that is simply absent in one capture is not mistaken for a strong signal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score

from .schema import FEATURE_COLUMNS

DATASET_COLUMN = "dataset"
LABEL_COLUMN = "binary_label"
SENTINEL = -999.0


@dataclass(frozen=True)
class DatasetInfo:
    """Small amount of context carried into reports and plot titles."""

    key: str
    label: str
    rows: int
    attacks: int

    @property
    def prevalence(self) -> float:
        return self.attacks / self.rows if self.rows else 0.0


def load_sample(
    path: str | Path,
    dataset: str,
    *,
    max_rows: int = 300_000,
    seed: int = 42,
    features: list[str] | None = None,
) -> pd.DataFrame:
    """Load a reservoir sample of one dataset with the canonical features."""
    if max_rows <= 0:
        raise ValueError("max_rows must be positive")
    columns = ["dataset", LABEL_COLUMN, "original_label", *(features or FEATURE_COLUMNS)]
    select = ", ".join(f'"{column}"' for column in columns)
    query = f"""
        SELECT * FROM (
            SELECT {select}
            FROM read_parquet(?)
            WHERE "{DATASET_COLUMN}" = ?
        )
        USING SAMPLE reservoir({int(max_rows)} ROWS) REPEATABLE ({int(seed)})
    """
    con = duckdb.connect()
    try:
        con.execute("PRAGMA threads=8")
        frame = con.execute(query, [str(path), dataset]).fetchdf()
    finally:
        con.close()
    if frame.empty:
        raise ValueError(f"No rows for dataset {dataset!r} in {path}")
    return frame


def _finite_mask(values: np.ndarray, sentinel: float) -> np.ndarray:
    return np.isfinite(values) & (values != sentinel)


def feature_label_stats(
    frame: pd.DataFrame,
    *,
    features: list[str] | None = None,
    sentinel: float = SENTINEL,
    label_column: str = LABEL_COLUMN,
) -> pd.DataFrame:
    """Compute per-feature correlation with the binary malicious label.

    Returns one row per feature with AUC, rank-biserial correlation
    (``2 * AUC - 1``), Spearman rho, class-wise missing rates and simple
    descriptive statistics.
    """
    columns = features or [name for name in FEATURE_COLUMNS if name in frame.columns]
    labels = pd.to_numeric(frame[label_column], errors="coerce").to_numpy()
    if not np.isin(labels, (0, 1)).all():
        raise ValueError("label column must contain only 0/1 values")

    rows: list[dict[str, object]] = []
    benign_all = labels == 0
    malicious_all = labels == 1

    for feature in columns:
        if feature not in frame.columns:
            raise ValueError(f"Missing feature column: {feature}")
        raw = pd.to_numeric(frame[feature], errors="coerce").to_numpy(dtype="float64")
        usable = _finite_mask(raw, sentinel)
        x = raw[usable]
        y = labels[usable]

        missing = ~usable
        row: dict[str, object] = {
            "feature": feature,
            "n": int(usable.sum()),
            "coverage": float(usable.mean()),
            "missing_benign": float(missing[benign_all].mean()) if benign_all.any() else np.nan,
            "missing_malicious": (
                float(missing[malicious_all].mean()) if malicious_all.any() else np.nan
            ),
            "n_benign": int((y == 0).sum()),
            "n_malicious": int((y == 1).sum()),
            "mean_benign": float(x[y == 0].mean()) if (y == 0).any() else np.nan,
            "mean_malicious": float(x[y == 1].mean()) if (y == 1).any() else np.nan,
            "median_benign": float(np.median(x[y == 0])) if (y == 0).any() else np.nan,
            "median_malicious": float(np.median(x[y == 1])) if (y == 1).any() else np.nan,
            "auc": np.nan,
            "rank_biserial": np.nan,
            "spearman": np.nan,
        }

        if len(x) > 1 and np.unique(x).size > 1 and (y == 0).any() and (y == 1).any():
            auc = float(roc_auc_score(y, x))
            row["auc"] = auc
            row["rank_biserial"] = 2.0 * auc - 1.0
            row["spearman"] = float(np.corrcoef(rankdata(x), y)[0, 1])

        rows.append(row)

    return pd.DataFrame(rows)


def compare_feature_label_stats(
    stats_by_dataset: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    """Merge per-dataset statistics and add cross-dataset deltas/flags."""
    merged: pd.DataFrame | None = None
    for key, stats in stats_by_dataset.items():
        keep = [
            "feature",
            "auc",
            "rank_biserial",
            "spearman",
            "coverage",
            "missing_benign",
            "missing_malicious",
        ]
        renamed = stats[keep].rename(
            columns={column: f"{column}_{key}" for column in keep if column != "feature"}
        )
        merged = renamed if merged is None else merged.merge(renamed, on="feature", how="outer")

    if merged is None:
        raise ValueError("stats_by_dataset must not be empty")

    keys = list(stats_by_dataset)
    for left, right in combinations(keys, 2):
        left_column = f"rank_biserial_{left}"
        right_column = f"rank_biserial_{right}"
        if not {left_column, right_column} <= set(merged.columns):
            continue
        delta_column = f"delta_{right}_{left}"
        merged[delta_column] = merged[right_column] - merged[left_column]
        merged[f"abs_{delta_column}"] = merged[delta_column].abs()
        merged[f"sign_flip_{left}_{right}"] = (
            (merged[left_column] * merged[right_column] < 0)
            & (merged[left_column].abs() >= 0.05)
            & (merged[right_column].abs() >= 0.05)
        )

    rb_columns = [column for column in merged.columns if column.startswith("rank_biserial_")]
    if rb_columns:
        merged["abs_rank_biserial_mean"] = merged[rb_columns].abs().mean(axis=1)
        merged["rank_biserial_mean"] = merged[rb_columns].mean(axis=1)

    return merged


def dataset_info(key: str, label: str, frame: pd.DataFrame) -> DatasetInfo:
    attacks = int(pd.to_numeric(frame[LABEL_COLUMN], errors="coerce").eq(1).sum())
    return DatasetInfo(key=key, label=label, rows=len(frame), attacks=attacks)


# Canonical families used to compare attack types across captures.  The raw
# labels contain many sub-variants ("DoS Hulk", "DoS Slowloris - Attempted",
# "FTP-Patator", ...); collapsing them makes the cross-dataset comparison
# meaningful without hiding the original label in the CSV.
ATTACK_TYPE_PREFIXES: tuple[tuple[str, str], ...] = (
    ("exploits", "Exploits"),
    ("fuzzers", "Fuzzers"),
    ("reconnaissance", "Reconnaissance"),
    ("generic", "Generic"),
    ("shellcode", "Shellcode"),
    ("backdoor", "Backdoor"),
    ("analysis", "Analysis"),
    ("worms", "Worms"),
    ("heartbleed", "Heartbleed"),
)


def canonical_attack_type(value: object) -> str:
    """Map a raw CICFlowMeter label to a comparable attack family."""
    text = re.sub(r"\s+", " ", str(value).strip()).lower()
    if text in {"benign", "0", "normal"}:
        return "Benign"
    if text.startswith("ddos"):
        return "DDoS"
    if text.startswith("dos"):
        return "DoS"
    if "portscan" in text or "port scan" in text:
        return "Portscan"
    if text.startswith("web attack"):
        return "Web Attack"
    if text.startswith("botnet"):
        return "Botnet"
    if text.startswith("infiltration"):
        return "Infiltration"
    if "bruteforce" in text or "brute force" in text or "patator" in text:
        return "Brute Force"
    for prefix, name in ATTACK_TYPE_PREFIXES:
        if text.startswith(prefix):
            return name
    return text.title()


@dataclass(frozen=True)
class AttackTypeResult:
    """Long-form per-family statistics plus inclusion counts."""

    stats: pd.DataFrame
    counts: pd.DataFrame
    skipped: pd.DataFrame


def attack_type_stats(
    frame: pd.DataFrame,
    *,
    features: list[str] | None = None,
    sentinel: float = SENTINEL,
    min_attacks: int = 50,
    min_benign: int = 200,
    max_benign: int = 200_000,
    max_attacks_per_type: int = 100_000,
    seed: int = 42,
    label_column: str = "original_label",
) -> AttackTypeResult:
    """Compute per-feature association for each attack family vs benign.

    Each family is compared only with benign flows, so the result describes the
    family signature rather than a one-vs-rest multiclass boundary.  Families
    below ``min_attacks`` in the sample are reported in ``skipped`` and excluded
    from the statistics.
    """
    if label_column not in frame.columns:
        raise ValueError(f"Missing label column: {label_column}")
    if "dataset" not in frame.columns:
        raise ValueError("frame must contain a dataset column")

    data = frame.copy()
    data["attack_type"] = data[label_column].map(canonical_attack_type)
    dataset = str(data["dataset"].iloc[0])
    benign = data[data[LABEL_COLUMN] == 0]
    attacks = data[data[LABEL_COLUMN] == 1]
    if len(benign) < min_benign:
        raise ValueError(
            f"{dataset}: only {len(benign)} benign rows, need {min_benign}"
        )

    benign_sample = benign.sample(
        n=min(len(benign), max_benign), random_state=seed
    )
    counts = (
        attacks.groupby("attack_type", dropna=False)
        .size()
        .reset_index(name="n")
        .sort_values("n", ascending=False)
        .reset_index(drop=True)
    )
    counts.insert(0, "dataset", dataset)
    counts["n_benign"] = len(benign_sample)
    counts["included"] = counts["n"] >= min_attacks
    skipped = counts.loc[~counts["included"], ["dataset", "attack_type", "n"]].copy()

    rows: list[pd.DataFrame] = []
    for attack_type, group in attacks.groupby("attack_type", dropna=False):
        if len(group) < min_attacks:
            continue
        sampled = group.sample(
            n=min(len(group), max_attacks_per_type), random_state=seed
        )
        subset = pd.concat([benign_sample, sampled], ignore_index=True)
        stats = feature_label_stats(
            subset,
            features=features,
            sentinel=sentinel,
            label_column=LABEL_COLUMN,
        )
        stats = stats.rename(
            columns={
                "n_malicious": "n_attack_in_sample",
                "missing_malicious": "missing_attack",
                "mean_malicious": "mean_attack",
                "median_malicious": "median_attack",
            }
        )
        stats.insert(0, "dataset", dataset)
        stats.insert(1, "attack_type", str(attack_type))
        stats["n_attack"] = len(sampled)
        stats["n_benign"] = len(benign_sample)
        stats["attack_share"] = len(sampled) / (len(sampled) + len(benign_sample))
        rows.append(stats)

    stats_frame = (
        pd.concat(rows, ignore_index=True)
        if rows
        else pd.DataFrame(columns=["dataset", "attack_type", "feature"])
    )
    return AttackTypeResult(stats=stats_frame, counts=counts, skipped=skipped)



def write_csv(frame: pd.DataFrame, path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(destination, index=False, float_format="%.6f")


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def write_markdown_report(
    comparison: pd.DataFrame,
    infos: list[DatasetInfo],
    path: str | Path,
    *,
    top_n: int = 15,
    figure_dir: str = "reports/feature-label/figures",
) -> None:
    """Write a compact Markdown report with the main tables."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        "# Feature–malicious label correlation",
        "",
        "Univariate association between each flow feature and the binary malicious",
        "label, computed separately per dataset. The primary effect size is the",
        "rank-biserial correlation `2 * AUC - 1`: positive means larger feature",
        "values are associated with malicious flows. Spearman's rho is reported as",
        "a cross-check. The `-999.0` sentinel is treated as missing; class-wise",
        "missing rates are in the CSV.",
        "",
        "## Samples",
        "",
        "Samples are random reservoirs from the deduplicated data. The 2018 sample",
        "is file-balanced (400k rows per source file), so its prevalence is a",
        "sampling artifact rather than the natural rate; rank-biserial/AUC is",
        "robust to that imbalance, Spearman's rho is not.",
        "",
        _markdown_table(
            ["Dataset", "Rows", "Malicious", "Prevalence"],
            [
                [info.label, f"{info.rows:,}", f"{info.attacks:,}", f"{info.prevalence:.2%}"]
                for info in infos
            ],
        ),
        "",
        "## Ranking per dataset",
        "",
        f"Top {top_n} features by absolute rank-biserial correlation.",
    ]

    for info in infos:
        rb = f"rank_biserial_{info.key}"
        rho = f"spearman_{info.key}"
        auc = f"auc_{info.key}"
        coverage = f"coverage_{info.key}"
        if rb not in comparison.columns:
            continue
        table = comparison.dropna(subset=[rb]).copy()
        table = table.reindex(table[rb].abs().sort_values(ascending=False).index).head(top_n)
        rows = [
            [
                str(row["feature"]),
                f"{row[rb]:+.3f}",
                f"{row[rho]:+.3f}",
                f"{row[auc]:.3f}",
                f"{row[coverage]:.1%}",
            ]
            for _, row in table.iterrows()
        ]
        lines += [
            "",
            f"### {info.label}",
            "",
            _markdown_table(
                ["Feature", "Rank-biserial", "Spearman", "AUC", "Coverage"], rows
            ),
        ]

    rb_columns = [
        column
        for column in comparison.columns
        if column.startswith("rank_biserial_") and column != "rank_biserial_mean"
    ]
    flip_counts = []
    for left, right in (("2017", "UNSW"), ("2017", "2018"), ("UNSW", "2018")):
        flip_column = f"sign_flip_{left.lower()}_{right.lower()}"
        if flip_column in comparison.columns:
            flip_counts.append(
                f"{int(comparison[flip_column].sum())} of {len(comparison)} "
                f"features flip sign between {left} and {right}"
            )
    if flip_counts:
        lines += ["", "## Key findings", ""]
        lines += [f"- {item}." for item in flip_counts]
        if {"delta_unsw_2017", "rank_biserial_2017", "rank_biserial_unsw"} <= set(
            comparison.columns
        ):
            top = comparison.loc[comparison["delta_unsw_2017"].abs().idxmax()]
            lines.append(
                f"- Largest 2017↔UNSW reversal: `{top['feature']}` "
                f"({top['rank_biserial_2017']:+.3f} → "
                f"{top['rank_biserial_unsw']:+.3f})."
            )
        if rb_columns:
            stable = comparison.dropna(subset=rb_columns).copy()
            same_sign = (stable[rb_columns] > 0.05).all(axis=1) | (
                stable[rb_columns] < -0.05
            ).all(axis=1)
            stable = stable[same_sign]
            if not stable.empty:
                stable = stable.sort_values(
                    "abs_rank_biserial_mean", ascending=False
                ).head(3)
                names = ", ".join(f"`{row['feature']}`" for _, row in stable.iterrows())
                lines.append(f"- Most stable associations: {names}.")
        lines.append("")

    def _comparison_table(
        title: str,
        left: str,
        right: str,
        delta: str,
        flip: str,
        *,
        flips_only: bool,
        exclude_flips: bool = False,
        limit: int = 20,
    ) -> None:
        required = {
            f"rank_biserial_{left.lower()}",
            f"rank_biserial_{right.lower()}",
            delta,
        }
        if not required <= set(comparison.columns):
            return
        if flips_only and flip not in comparison.columns:
            return
        table = comparison.dropna(subset=list(required))
        if flips_only:
            table = table[table[flip]]
        elif exclude_flips and flip in comparison.columns:
            table = table[~table[flip].fillna(False)]
        table = table.reindex(table[delta].abs().sort_values(ascending=False).index).head(limit)
        rows = [
            [
                str(row["feature"]),
                f"{row[f'rank_biserial_{left.lower()}']:+.3f}",
                f"{row[f'rank_biserial_{right.lower()}']:+.3f}",
                f"{row[delta]:+.3f}",
            ]
            for _, row in table.iterrows()
        ]
        nonlocal lines
        lines += ["", f"## {title}", "", _markdown_table(
            ["Feature", left, right, "Delta"], rows
        )]

    _comparison_table(
        "Largest sign flips: 2017 vs UNSW",
        "2017",
        "UNSW",
        "delta_unsw_2017",
        "sign_flip_2017_unsw",
        flips_only=True,
    )
    _comparison_table(
        "Largest changes: 2017 vs UNSW",
        "2017",
        "UNSW",
        "delta_unsw_2017",
        "sign_flip_2017_unsw",
        flips_only=False,
        exclude_flips=True,
    )
    _comparison_table(
        "Largest sign flips: 2017 vs 2018",
        "2017",
        "2018",
        "delta_2018_2017",
        "sign_flip_2017_2018",
        flips_only=True,
    )
    _comparison_table(
        "Largest changes: 2017 vs 2018",
        "2017",
        "2018",
        "delta_2018_2017",
        "sign_flip_2017_2018",
        flips_only=False,
        exclude_flips=True,
    )
    _comparison_table(
        "Largest sign flips: UNSW vs 2018",
        "UNSW",
        "2018",
        "delta_2018_unsw",
        "sign_flip_unsw_2018",
        flips_only=True,
    )
    _comparison_table(
        "Largest changes: UNSW vs 2018",
        "UNSW",
        "2018",
        "delta_2018_unsw",
        "sign_flip_unsw_2018",
        flips_only=False,
        exclude_flips=True,
    )

    rb_columns = [
        column
        for column in comparison.columns
        if column.startswith("rank_biserial_") and column != "rank_biserial_mean"
    ]
    if len(rb_columns) >= 2:
        stable = comparison.dropna(subset=rb_columns).copy()
        same_sign = (stable[rb_columns] > 0.05).all(axis=1) | (
            stable[rb_columns] < -0.05
        ).all(axis=1)
        stable = stable[same_sign]
        if not stable.empty:
            stable = stable.reindex(
                stable["abs_rank_biserial_mean"].sort_values(ascending=False).index
            ).head(15)
            labels = {info.key: info.label for info in infos}
            headers = ["Feature"] + [
                labels.get(column.removeprefix("rank_biserial_"), column)
                for column in rb_columns
            ] + ["Mean |rb|"]
            rows = [
                [str(row["feature"])]
                + [f"{row[column]:+.3f}" for column in rb_columns]
                + [f"{row['abs_rank_biserial_mean']:.3f}"]
                for _, row in stable.iterrows()
            ]
            lines += [
                "",
                "## Most stable associations",
                "",
                "Features whose association keeps the same sign in every dataset and",
                "exceeds |0.05| in each. These are the candidates for portable signal.",
                "",
                _markdown_table(headers, rows),
            ]

    lines += [
        "",
        "## Figures",
        "",
        f"- Per-dataset bars: `{figure_dir}/corr_<dataset>.png`",
        f"- Feature × dataset heatmap: `{figure_dir}/corr_heatmap.png`",
        f"- Dumbbell comparisons: `{figure_dir}/dumbbell_<left>_vs_<right>.png`",
        f"- Scatter comparisons: `{figure_dir}/scatter_<left>_vs_<right>.png`",
        "",
        "## Reading notes",
        "",
        "- These are univariate associations. The Random Forest can exploit",
        "  interactions, so a feature with a weak marginal correlation can still be",
        "  important, and a strong marginal correlation can be redundant.",
        "- A sign flip means the feature points in opposite directions in the two",
        "  captures. This is the signature expected from a change in attack mix",
        "  (e.g. DDoS in 2017 versus Exploits/Fuzzers in UNSW) or from a change in",
        "  capture/feature-extraction behaviour.",
        "- Correlation is not causation; use the per-family tables and the LODO",
        "  ablations to decide which features to drop or normalise.",
        "- Spearman's rho is attenuated by class prevalence (17% attacks in 2017",
        "  versus 4% in UNSW), so compare signs and rank-biserial magnitudes across",
        "  datasets rather than the absolute rho values.",
    ]
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
