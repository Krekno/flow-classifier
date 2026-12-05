import json

from src.flowclassifier.report import summarize_runs


def test_summarize_runs_writes_table(tmp_path):
    runs = tmp_path / "runs"
    run_dir = runs / "20260101-000000_rf_time"
    run_dir.mkdir(parents=True)
    (run_dir / "metrics.json").write_text(
        json.dumps(
            {
                "rows": 100,
                "positives": 10,
                "threshold": 0.5,
                "precision": 0.9,
                "recall": 0.8,
                "f1": 0.85,
                "fpr": 0.01,
                "roc_auc": 0.99,
                "pr_auc": 0.9,
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "run.json").write_text(
        json.dumps({"test_rows": 100, "threshold": 0.5}), encoding="utf-8"
    )

    cfg = {
        "_root": str(tmp_path),
        "paths": {
            "processed": str(tmp_path / "processed"),
            "runs": str(runs),
        },
    }
    out = summarize_runs(cfg)
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "rf_time" in text
    assert "0.850" in text
