"""aggregate() on the committed runs with scrat-core blocked."""

import csv
import importlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def test_aggregate_without_scrat_core(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "scrat_core", None)
    monkeypatch.setitem(sys.modules, "scrat_core.calibration", None)
    monkeypatch.delitem(sys.modules, "scrat_fca_crypto.eval.metrics", raising=False)
    metrics = importlib.import_module("scrat_fca_crypto.eval.metrics")

    out = tmp_path / "primary_metrics.csv"
    labels = metrics.load_labels(REPO / "benchmark/eval/labels.jsonl")
    metrics.aggregate(REPO / "runs", labels, out, calibrators_dir=REPO / "runs/calibrators")

    with out.open() as fh:
        rows = {(r["principle_id"], r["method"], r["split"]): r for r in csv.DictReader(fh)}
    row = rows["PRINCIPLE_CONSUMER_DUTY_FAIR_VALUE", "bge", "adversarial"]
    assert row["n"] == "12"
    assert row["accuracy"] == "0.6667"
    assert row["ece_raw"] == row["ece_calibrated"] == "nan"
