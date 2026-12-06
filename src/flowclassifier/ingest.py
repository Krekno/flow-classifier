"""CSV audit, ingestion, deduplication and split construction."""
from __future__ import annotations

import glob as globlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from .config import enabled_datasets, ensure_directories, load_config
from .schema import (
    FEATURE_COLUMNS,
    FLOW_ID_RAW,
    LABEL_RAW,
    PROTOCOL_RAW,
    RAW_FEATURES,
    TIMESTAMP_RAW,
)


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _s(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _p(path: str | Path) -> str:
    return _s(Path(path).as_posix())


def _configure(con: duckdb.DuckDBPyConnection, cfg: dict[str, Any]) -> None:
    dcfg = cfg.get("duckdb", {})
    con.execute(f"SET memory_limit={_s(str(dcfg.get('memory_limit', '6GB')))}")
    con.execute(f"SET threads={int(dcfg.get('threads', 8))}")


def _feature_expr(raw: str, canonical: str) -> str:
    value = f"TRY_CAST({_q(raw)} AS DOUBLE)"
    return (
        f"CAST(CASE WHEN isinf({value}) THEN NULL ELSE {value} END AS REAL) "
        f"AS {_q(canonical)}"
    )


def feature_select_sql() -> str:
    exprs = [_feature_expr(raw, canonical) for raw, canonical in zip(RAW_FEATURES, FEATURE_COLUMNS[:-1])]
    exprs.append(f"TRY_CAST({_q(PROTOCOL_RAW)} AS REAL) AS {_q('protocol')}")
    return ",\n        ".join(exprs)


def timestamp_expr(fmt: str | None) -> str:
    if not fmt:
        return f"TRY_CAST({_q(TIMESTAMP_RAW)} AS TIMESTAMP)"
    return f"TRY_STRPTIME({_q(TIMESTAMP_RAW)}, {_s(fmt)})"


def ingest(cfg: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
    """Read enabled CSVs, select model columns and write cleaned parquet files."""
    directories = ensure_directories(cfg)
    con = duckdb.connect()
    _configure(con, cfg)
    results: dict[str, Any] = {}

    for name, dataset in enabled_datasets(cfg).items():
        out_path = directories["clean"] / f"{name}.parquet"
        if out_path.exists() and not force:
            rows = con.execute(f"SELECT COUNT(*) FROM read_parquet({_p(out_path)})").fetchone()[0]
            results[name] = {"rows": int(rows), "path": str(out_path), "skipped": True}
            print(f"[ingest] {name}: {rows:,} rows already exist, skipping (use --force)")
            continue

        glob = dataset["glob"]
        ts_expr = timestamp_expr(dataset.get("timestamp_format"))
        sql = f"""
        COPY (
            WITH src AS (
                SELECT
                    {_s(name)} AS dataset,
                    parse_filename(filename) AS source_file,
                    {ts_expr} AS timestamp,
                    CAST({_q(FLOW_ID_RAW)} AS VARCHAR) AS flow_id,
                    TRIM(CAST({_q(LABEL_RAW)} AS VARCHAR)) AS original_label,
                    CASE
                        WHEN lower(trim(CAST({_q(LABEL_RAW)} AS VARCHAR))) = 'benign' THEN 0
                        ELSE 1
                    END::TINYINT AS binary_label,
                    {feature_select_sql()}
                FROM read_csv({_p(glob)}, header=true, union_by_name=true, filename=true)
            )
            SELECT src.*, CAST(timestamp AS DATE) AS date
            FROM src
        ) TO {_p(out_path)} (FORMAT PARQUET, COMPRESSION ZSTD)
        """
        print(f"[ingest] {name}: reading {glob}")
        con.execute(sql)
        rows = con.execute(f"SELECT COUNT(*) FROM read_parquet({_p(out_path)})").fetchone()[0]
        results[name] = {"rows": int(rows), "path": str(out_path), "skipped": False}
        print(f"[ingest] {name}: wrote {rows:,} rows -> {out_path}")

    return results


def _base_hash_cte(path: Path) -> str:
    hashed = ", ".join(_q(column) for column in FEATURE_COLUMNS)
    return f"""
        SELECT *, hash({hashed}) AS row_hash
        FROM read_parquet({_p(path)})
    """


def _dataset_audit(con: duckdb.DuckDBPyConnection, name: str, path: Path) -> dict[str, Any]:
    base = _base_hash_cte(path)
    summary = con.execute(
        f"""
        WITH base AS ({base})
        SELECT
            COUNT(*) AS rows,
            COUNT(DISTINCT row_hash) AS unique_rows,
            COUNT(*) - COUNT(DISTINCT row_hash) AS duplicate_rows,
            SUM(CASE WHEN binary_label = 0 THEN 1 ELSE 0 END) AS benign,
            SUM(CASE WHEN binary_label = 1 THEN 1 ELSE 0 END) AS attack,
            COUNT(*) FILTER (WHERE timestamp IS NULL) AS null_timestamps,
            MIN(timestamp) AS min_timestamp,
            MAX(timestamp) AS max_timestamp,
            COUNT(DISTINCT date) AS n_dates
        FROM base
        """
    ).fetchdf()
    conflicts = con.execute(
        f"""
        WITH base AS ({base})
        SELECT COUNT(*) AS conflicting_groups FROM (
            SELECT row_hash FROM base
            GROUP BY row_hash
            HAVING COUNT(DISTINCT binary_label) > 1
        )
        """
    ).fetchone()[0]
    labels = con.execute(
        f"""
        WITH base AS ({base})
        SELECT original_label, binary_label, COUNT(*) AS n
        FROM base
        GROUP BY original_label, binary_label
        ORDER BY n DESC
        """
    ).fetchdf()
    dates = con.execute(
        f"""
        WITH base AS ({base})
        SELECT CAST(date AS VARCHAR) AS date, binary_label, COUNT(*) AS n
        FROM base
        GROUP BY date, binary_label
        ORDER BY date, binary_label
        """
    ).fetchdf()
    nan_exprs = ",\n            ".join(
        f"SUM(CASE WHEN {_q(column)} IS NULL THEN 1 ELSE 0 END) AS {_q(column)}"
        for column in FEATURE_COLUMNS
    )
    nan_counts = con.execute(
        f"""
        WITH base AS ({base})
        SELECT {nan_exprs} FROM base
        """
    ).fetchdf()
    nan_nonzero = {k: int(v) for k, v in nan_counts.iloc[0].items() if int(v) > 0}

    return {
        "path": str(path),
        "rows": int(summary.loc[0, "rows"]),
        "unique_rows": int(summary.loc[0, "unique_rows"]),
        "duplicate_rows": int(summary.loc[0, "duplicate_rows"]),
        "duplicate_rate": float(summary.loc[0, "duplicate_rows"] / max(summary.loc[0, "rows"], 1)),
        "benign": int(summary.loc[0, "benign"]),
        "attack": int(summary.loc[0, "attack"]),
        "null_timestamps": int(summary.loc[0, "null_timestamps"]),
        "min_timestamp": str(summary.loc[0, "min_timestamp"]),
        "max_timestamp": str(summary.loc[0, "max_timestamp"]),
        "n_dates": int(summary.loc[0, "n_dates"]),
        "conflicting_binary_groups": int(conflicts),
        "labels": labels.to_dict(orient="records"),
        "dates": dates.to_dict(orient="records"),
        "nan_nonzero": nan_nonzero,
    }


def audit(cfg: dict[str, Any]) -> dict[str, Any]:
    """Compute a compact data-quality report for cleaned and deduplicated data."""
    directories = ensure_directories(cfg)
    con = duckdb.connect()
    _configure(con, cfg)
    report: dict[str, Any] = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "clean": {},
        "dedup": {},
    }
    for name in enabled_datasets(cfg):
        clean_path = directories["clean"] / f"{name}.parquet"
        if not clean_path.exists():
            raise FileNotFoundError(f"Missing cleaned parquet: {clean_path}. Run ingest first.")
        print(f"[audit] {name}: clean")
        report["clean"][name] = _dataset_audit(con, name, clean_path)
        dedup_path = directories["dedup"] / f"{name}.parquet"
        if dedup_path.exists():
            print(f"[audit] {name}: dedup")
            report["dedup"][name] = _dataset_audit(con, name, dedup_path)

    out = directories["processed"] / "audit.json"
    out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"[audit] wrote {out}")
    return report


def dedup(cfg: dict[str, Any]) -> dict[str, Any]:
    """Drop exact duplicate feature rows and ambiguous-label duplicate groups."""
    directories = ensure_directories(cfg)
    con = duckdb.connect()
    _configure(con, cfg)
    results: dict[str, Any] = {}

    for name in enabled_datasets(cfg):
        clean_path = directories["clean"] / f"{name}.parquet"
        out_path = directories["dedup"] / f"{name}.parquet"
        if not clean_path.exists():
            raise FileNotFoundError(f"Missing cleaned parquet: {clean_path}. Run ingest first.")
        base = _base_hash_cte(clean_path)
        sql = f"""
        COPY (
            WITH base AS ({base}),
            conflicts AS (
                SELECT row_hash FROM base
                GROUP BY row_hash
                HAVING COUNT(DISTINCT binary_label) > 1
            ),
            ranked AS (
                SELECT *,
                       ROW_NUMBER() OVER (
                           PARTITION BY row_hash
                           ORDER BY timestamp NULLS LAST, flow_id
                       ) AS rn
                FROM base
                WHERE row_hash NOT IN (SELECT row_hash FROM conflicts)
            )
            SELECT * EXCLUDE (rn)
            FROM ranked
            WHERE rn = 1
        ) TO {_p(out_path)} (FORMAT PARQUET, COMPRESSION ZSTD)
        """
        print(f"[dedup] {name}: deduplicating")
        con.execute(sql)
        before, after, conflicts = con.execute(
            f"""
            WITH base AS ({base})
            SELECT
                (SELECT COUNT(*) FROM base) AS before,
                (SELECT COUNT(*) FROM read_parquet({_p(out_path)})) AS after,
                (SELECT COUNT(*) FROM (
                    SELECT row_hash FROM base
                    GROUP BY row_hash
                    HAVING COUNT(DISTINCT binary_label) > 1
                )) AS conflicts
            """
        ).fetchone()
        results[name] = {
            "before": int(before),
            "after": int(after),
            "removed": int(before - after),
            "conflicting_groups_dropped": int(conflicts),
            "path": str(out_path),
        }
        print(
            f"[dedup] {name}: {before:,} -> {after:,} rows "
            f"({before - after:,} removed, {conflicts:,} conflicting groups)"
        )

    return results


def _split_day_case(cfg: dict[str, Any]) -> str:
    branches: list[str] = []
    for name, dataset in enabled_datasets(cfg).items():
        split = dataset.get("split_day") or {}
        val_date = split.get("val_date")
        test_date = split.get("test_date")
        if not val_date or not test_date:
            continue
        branches.append(
            f"""
            WHEN {_s(name)} THEN
                CASE
                    WHEN date < DATE {_s(str(val_date))} THEN 'train'
                    WHEN date < DATE {_s(str(test_date))} THEN 'val'
                    ELSE 'test'
                END
            """
        )
    if not branches:
        return "split_time"
    return "CASE dataset\n" + "\n".join(branches) + "\nELSE split_time END"


def build_dataset(cfg: dict[str, Any]) -> dict[str, Any]:
    """Combine deduplicated datasets and assign temporal split columns."""
    directories = ensure_directories(cfg)
    con = duckdb.connect()
    _configure(con, cfg)
    dedup_files = [
        directories["dedup"] / f"{name}.parquet"
        for name in enabled_datasets(cfg)
        if (directories["dedup"] / f"{name}.parquet").exists()
    ]
    if not dedup_files:
        raise FileNotFoundError("No deduplicated parquet files. Run dedup first.")
    missing = [
        name
        for name in enabled_datasets(cfg)
        if not (directories["dedup"] / f"{name}.parquet").exists()
    ]
    if missing:
        raise FileNotFoundError(f"Missing deduplicated parquet for: {missing}")

    sources = ", ".join(_p(path) for path in dedup_files)
    out_path = directories["processed"] / "dataset.parquet"
    split_cfg = cfg.get("split", {})
    val_frac = float(split_cfg.get("val_frac", 0.15))
    test_frac = float(split_cfg.get("test_frac", 0.15))
    train_frac = 1.0 - val_frac - test_frac
    if not 0 < train_frac < 1:
        raise ValueError("Invalid split fractions")

    day_case = _split_day_case(cfg)
    sql = f"""
    COPY (
        WITH base AS (
            SELECT * FROM read_parquet([{sources}])
            WHERE timestamp IS NOT NULL
        ),
        ranked AS (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY dataset, source_file
                       ORDER BY timestamp, row_hash
                   ) AS rn,
                   COUNT(*) OVER (PARTITION BY dataset, source_file) AS n
            FROM base
        ),
        time_split AS (
            SELECT *,
                   CASE
                       WHEN rn <= {train_frac:.10f} * n THEN 'train'
                       WHEN rn <= {train_frac + val_frac:.10f} * n THEN 'val'
                       ELSE 'test'
                   END AS split_time
            FROM ranked
        )
        SELECT * EXCLUDE (rn, n),
               {day_case} AS split_day
        FROM time_split
    ) TO {_p(out_path)} (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    print("[build] combining datasets and assigning splits")
    con.execute(sql)
    summary = con.execute(
        f"""
        SELECT dataset, split_time, split_day,
               COUNT(*) AS rows,
               SUM(CASE WHEN binary_label = 1 THEN 1 ELSE 0 END) AS attack,
               SUM(CASE WHEN binary_label = 0 THEN 1 ELSE 0 END) AS benign
        FROM read_parquet({_p(out_path)})
        GROUP BY dataset, split_time, split_day
        ORDER BY dataset, split_time, split_day
        """
    ).fetchdf()
    summary_path = directories["processed"] / "split_summary.csv"
    summary.to_csv(summary_path, index=False)
    report = {
        "rows": int(summary["rows"].sum()),
        "path": str(out_path),
        "split_summary": summary.to_dict(orient="records"),
    }
    (directories["processed"] / "split_summary.json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(f"[build] wrote {report['rows']:,} rows -> {out_path}")
    print(summary.to_string(index=False))
    return report


def sample_external(
    cfg: dict[str, Any],
    *,
    name: str,
    pattern: str,
    per_file_rows: int = 400_000,
    output: str | Path = "external-sample.parquet",
    timestamp_format: str | None = None,
    seed: int = 42,
    force: bool = False,
) -> dict[str, Any]:
    """Build a fixed-size sample of an external CICFlowMeter dataset.

    Each CSV matched by ``pattern`` contributes at most ``per_file_rows`` rows,
    drawn with DuckDB's reservoir sampler.  The output uses the canonical
    feature schema so it can be scored by any saved artifact without touching
    the training pipeline.
    """
    if per_file_rows <= 0:
        raise ValueError("per_file_rows must be positive")
    files = sorted(globlib.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No CSV files match {pattern}")

    directories = ensure_directories(cfg)
    out_path = Path(output)
    if not out_path.is_absolute():
        out_path = directories["processed"] / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists() and not force:
        con = duckdb.connect()
        _configure(con, cfg)
        rows = con.execute(f"SELECT COUNT(*) FROM read_parquet({_p(out_path)})").fetchone()[0]
        print(f"[sample] {out_path} already has {rows:,} rows (use --force)")
        return {"path": str(out_path), "rows": int(rows), "skipped": True}

    ts_expr = timestamp_expr(timestamp_format)
    hash_columns = ", ".join(_q(column) for column in FEATURE_COLUMNS)
    branches = []
    for file in files:
        branches.append(
            f"""
            SELECT
                {_s(name)} AS dataset,
                parse_filename(filename) AS source_file,
                {ts_expr} AS timestamp,
                CAST({_q(FLOW_ID_RAW)} AS VARCHAR) AS flow_id,
                TRIM(CAST({_q(LABEL_RAW)} AS VARCHAR)) AS original_label,
                CASE
                    WHEN lower(trim(CAST({_q(LABEL_RAW)} AS VARCHAR))) = 'benign' THEN 0
                    ELSE 1
                END::TINYINT AS binary_label,
                {feature_select_sql()}
            FROM read_csv({_p(file)}, header=true, union_by_name=true, filename=true)
            USING SAMPLE reservoir({int(per_file_rows)} ROWS) REPEATABLE ({int(seed)})
            """
        )

    sql = f"""
    COPY (
        WITH sampled AS (
            {" UNION ALL ".join(branches)}
        )
        SELECT sampled.*,
               CAST(timestamp AS DATE) AS date,
               hash({hash_columns}) AS row_hash
        FROM sampled
    ) TO {_p(out_path)} (FORMAT PARQUET, COMPRESSION ZSTD)
    """
    con = duckdb.connect()
    _configure(con, cfg)
    print(f"[sample] {name}: {len(files)} files x {per_file_rows:,} rows -> {out_path}")
    con.execute(sql)
    summary = con.execute(
        f"""
        SELECT COUNT(*) AS rows,
               SUM(CASE WHEN binary_label = 1 THEN 1 ELSE 0 END) AS attack,
               SUM(CASE WHEN binary_label = 0 THEN 1 ELSE 0 END) AS benign,
               COUNT(DISTINCT source_file) AS files,
               MIN(date) AS first_date,
               MAX(date) AS last_date
        FROM read_parquet({_p(out_path)})
        """
    ).fetchdf().iloc[0]
    report = {
        "name": name,
        "path": str(out_path),
        "rows": int(summary["rows"]),
        "attack": int(summary["attack"]),
        "benign": int(summary["benign"]),
        "files": int(summary["files"]),
        "first_date": str(summary["first_date"]),
        "last_date": str(summary["last_date"]),
        "per_file_rows": int(per_file_rows),
        "seed": int(seed),
        "skipped": False,
    }
    print(
        f"[sample] wrote {report['rows']:,} rows "
        f"({report['attack']:,} attack / {report['benign']:,} benign) -> {out_path}"
    )
    return report


SPLIT_COLUMNS = {"time": "split_time", "day": "split_day"}


def verify_splits(cfg: dict[str, Any], *, split: str = "time") -> dict[str, Any]:
    """Check that no feature-identical row appears in more than one split.

    Duplicates are removed before splitting, so a non-zero overlap here means
    the ETL or split code regressed and the reported metrics would be leaked.
    """
    if split not in SPLIT_COLUMNS:
        raise ValueError(f"Unknown split: {split}")
    split_col = SPLIT_COLUMNS[split]
    directories = ensure_directories(cfg)
    path = directories["processed"] / "dataset.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}. Run build first.")
    con = duckdb.connect()
    _configure(con, cfg)

    summary = con.execute(
        f"""
        SELECT {_q(split_col)} AS split,
               COUNT(*) AS rows,
               COUNT(DISTINCT row_hash) AS unique_rows,
               SUM(CASE WHEN binary_label = 1 THEN 1 ELSE 0 END) AS attack,
               SUM(CASE WHEN binary_label = 0 THEN 1 ELSE 0 END) AS benign
        FROM read_parquet({_p(path)})
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchdf()

    by_dataset = con.execute(
        f"""
        SELECT dataset, {_q(split_col)} AS split,
               COUNT(*) AS rows,
               SUM(CASE WHEN binary_label = 1 THEN 1 ELSE 0 END) AS attack,
               SUM(CASE WHEN binary_label = 0 THEN 1 ELSE 0 END) AS benign
        FROM read_parquet({_p(path)})
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchdf()

    overlap = con.execute(
        f"""
        WITH base AS (
            SELECT row_hash, {_q(split_col)} AS split
            FROM read_parquet({_p(path)})
        )
        SELECT COUNT(*) AS overlapping_hashes FROM (
            SELECT row_hash FROM base
            GROUP BY row_hash
            HAVING COUNT(DISTINCT split) > 1
        )
        """
    ).fetchone()[0]

    # Also check for labels that disagree on an identical feature vector.
    conflicts = con.execute(
        f"""
        WITH base AS (SELECT row_hash, binary_label FROM read_parquet({_p(path)}))
        SELECT COUNT(*) FROM (
            SELECT row_hash FROM base
            GROUP BY row_hash
            HAVING COUNT(DISTINCT binary_label) > 1
        )
        """
    ).fetchone()[0]

    # And confirm that no identical flow appears in both source datasets.
    cross_dataset = con.execute(
        f"""
        WITH base AS (
            SELECT row_hash, dataset FROM read_parquet({_p(path)})
        )
        SELECT COUNT(*) FROM (
            SELECT row_hash FROM base
            GROUP BY row_hash
            HAVING COUNT(DISTINCT dataset) > 1
        )
        """
    ).fetchone()[0]

    report = {
        "split": split_col,
        "rows": int(summary["rows"].sum()),
        "overlapping_hashes": int(overlap),
        "conflicting_label_hashes": int(conflicts),
        "cross_dataset_hashes": int(cross_dataset),
        "ok": bool(overlap == 0 and conflicts == 0 and cross_dataset == 0),
        "summary": summary.to_dict(orient="records"),
        "by_dataset": by_dataset.to_dict(orient="records"),
    }
    out = directories["processed"] / f"verify_{split}.json"
    out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(
        f"[verify] split={split_col} rows={report['rows']:,} "
        f"overlap={report['overlapping_hashes']} conflicts={report['conflicting_label_hashes']} "
        f"cross_dataset={report['cross_dataset_hashes']} ok={report['ok']}"
    )
    if not report["ok"]:
        raise AssertionError(f"Split verification failed; see {out}")
    return report


def run_data_pipeline(cfg: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
    """Convenience function: ingest -> audit -> dedup -> build."""
    ingest_result = ingest(cfg, force=force)
    audit(cfg)
    dedup_result = dedup(cfg)
    build_result = build_dataset(cfg)
    audit(cfg)
    verify_time = verify_splits(cfg, split="time")
    verify_day = verify_splits(cfg, split="day")
    return {
        "ingest": ingest_result,
        "dedup": dedup_result,
        "build": build_result,
        "verify": {"time": verify_time["ok"], "day": verify_day["ok"]},
    }


if __name__ == "__main__":
    run_data_pipeline(load_config())
