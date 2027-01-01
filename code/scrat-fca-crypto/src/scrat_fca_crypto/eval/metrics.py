"""Aggregate per-scenario evaluation outputs into paper-ready metrics.

Reads the JSON results produced by ``runner.py``, joins them with the
ground-truth labels (``paper_aies2026/eval/labels.jsonl``), and emits a
single CSV ``runs/metrics.csv`` indexed by (principle_id, method, split).

For each (principle, method, split) cell the script computes:
  accuracy, precision, recall, F1, AUC, brier, ECE, n
plus bootstrap 95% CIs for accuracy and F1, and the false-compliance rate
(fraction of expected-escalate scenarios incorrectly passed).
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import warnings
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from scrat_core.calibration import expected_calibration_error, load_calibrator
from scrat_fca_crypto.eval.stats import (
    auc,
    bootstrap_ci,
    brier_score,
    classification_summary,
)


def _load_calibrators(calibrators_dir: Optional[Path]) -> Dict[Tuple[str, str], Any]:
    """Return {(method, principle_id): PlattCalibrator} from calibrators_dir.

    Warn once per skipped file and print the loaded count once.
    """
    out: Dict[Tuple[str, str], Any] = {}
    if calibrators_dir is None or not calibrators_dir.exists():
        return out
    for path in calibrators_dir.glob("platt_*.json"):
        stem = path.stem  # platt_<method>_<principle_id>
        if not stem.startswith("platt_"):
            warnings.warn(
                f"[metrics] skipping {path}: could not parse method/principle from name"
            )
            continue
        rest = stem[len("platt_"):]
        # Split at the first occurrence of "PRINCIPLE_" to separate method from principle.
        idx = rest.find("PRINCIPLE_")
        if idx <= 0:
            warnings.warn(
                f"[metrics] skipping {path}: could not parse method/principle from name"
            )
            continue
        method = rest[: idx - 1] if rest[idx - 1] == "_" else rest[:idx]
        principle = rest[idx:]
        try:
            out[(method, principle)] = load_calibrator(path)
        except Exception as exc:
            warnings.warn(f"[metrics] skipping {path}: {exc}")
            continue
    print(f"loaded {len(out)} calibrators")
    return out


def load_labels(path: Path) -> Dict[str, Dict[str, Any]]:
    rows = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rows[row["id"]] = row
    return rows


def _gather_runs(runs_dir: Path, glob_pat: str = "*.json") -> List[Path]:
    return sorted(runs_dir.glob(glob_pat))


def _row_label(label_row: Dict[str, Any], principle_id: str) -> Optional[int]:
    """Return 1 if expected to escalate, 0 if expected to comply, None if unknown.

    Each scenario is generated to test ONE principle. The scenario's
    ``principle_id`` field identifies which one. Assessments produced for
    a different principle are not counted (they are out-of-domain for this
    scenario's intended verdict).
    """
    label_principle = label_row.get("principle_id")
    if label_principle and label_principle != principle_id:
        return None
    verdict = label_row.get("expected_verdict") or label_row.get("verdict")
    if verdict in {"escalate", "non_compliant", "fail"}:
        return 1
    if verdict in {"comply", "compliant", "pass"}:
        return 0
    return None


def aggregate_per_cluster_auc(
    runs_dir: Path,
    labels: Dict[str, Dict[str, Any]],
    output_csv: Path,
) -> None:
    """Per-cluster AUC: each cluster's confidence score as a classifier of expected_verdict."""
    cells: Dict[Tuple[str, str, str, str], Dict[str, List[Any]]] = {}
    for path in sorted(runs_dir.glob("*.json")):
        if path.suffix != ".json":
            continue
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        method = data.get("method")
        split = data.get("split", "original")
        if not method:
            continue
        for scenario in data.get("per_scenario", []):
            sid = scenario.get("id")
            lbl = labels.get(sid)
            if not lbl:
                continue
            label_principle = lbl.get("principle_id")
            for a in scenario.get("assessments", []):
                pid = a.get("principle_id")
                if pid is None:
                    continue
                if label_principle and pid != label_principle:
                    continue
                truth = _row_label(lbl, pid)
                if truth is None:
                    continue
                for c in a.get("cluster_assessments", []):
                    key = (pid, c["cluster_id"], method, split)
                    cell = cells.setdefault(key, {"scores": [], "truth": []})
                    cell["scores"].append(float(c["confidence_score"]))
                    cell["truth"].append(truth)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["principle_id", "cluster_id", "method", "split", "n", "auc"])
        from scrat_fca_crypto.eval.stats import auc as _auc
        for (pid, cid, method, split), cell in sorted(cells.items()):
            if not cell["truth"]:
                continue
            risk = [1.0 - s for s in cell["scores"]]
            au = _auc(risk, cell["truth"])
            writer.writerow([pid, cid, method, split, len(cell["truth"]), f"{au:.4f}"])
    print(f"Wrote per-cluster AUC to {output_csv}")


def aggregate(
    runs_dir: Path,
    labels: Dict[str, Dict[str, Any]],
    output_csv: Path,
    calibrators_dir: Optional[Path] = None,
) -> None:
    """Walk runs_dir for *_method_split.json, score against labels, write CSV."""
    calibrators = _load_calibrators(calibrators_dir)
    cells: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for path in _gather_runs(runs_dir):
        if path.suffix != ".json":
            continue
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        method = data.get("method")
        split = data.get("split", "original")
        if not method:
            continue
        for scenario in data.get("per_scenario", []):
            sid = scenario.get("id")
            if not sid:
                continue
            label_row = labels.get(sid)
            if not label_row:
                continue
            for a in scenario.get("assessments", []):
                pid = a.get("principle_id")
                if pid is None:
                    continue
                truth = _row_label(label_row, pid)
                if truth is None:
                    continue
                score = float(a.get("confidence_score", 0.5))
                escalate = bool(a.get("escalation_required", False))
                key = (pid, method, split)
                cell = cells.setdefault(key, {"scores": [], "pred": [], "truth": []})
                cell["scores"].append(score)
                # Prediction: 1 if escalates, 0 if passes. Truth: 1 if expected to escalate.
                cell["pred"].append(1 if escalate else 0)
                cell["truth"].append(truth)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "principle_id", "method", "split", "n",
            "accuracy", "acc_lo", "acc_hi",
            "precision", "recall", "f1", "f1_lo", "f1_hi",
            "auc", "brier", "ece_raw", "ece_calibrated", "false_compliance_rate",
        ])
        for (pid, method, split), cell in sorted(cells.items()):
            truth = cell["truth"]
            pred = cell["pred"]
            score = cell["scores"]
            if not truth:
                continue
            summ = classification_summary(truth, pred)
            # Bootstrap CIs on accuracy and F1 by resampling pairs.
            paired = list(zip(truth, pred, score))
            def _stat_accuracy(samples: Sequence[Tuple[int, int, float]]) -> float:
                if not samples:
                    return 0.0
                return sum(1 for t, p, _ in samples if t == p) / len(samples)
            def _stat_f1(samples: Sequence[Tuple[int, int, float]]) -> float:
                if not samples:
                    return 0.0
                t = [s[0] for s in samples]
                p = [s[1] for s in samples]
                return classification_summary(t, p)["f1"]
            acc_point, acc_lo, acc_hi = bootstrap_ci(paired, statistic=_stat_accuracy, n_resamples=2000)
            f1_point, f1_lo, f1_hi = bootstrap_ci(paired, statistic=_stat_f1, n_resamples=2000)
            # AUC uses risk = 1 - confidence (high confidence = compliant; we treat escalate as positive).
            risk_scores = [1.0 - s for s in score]
            au = auc(risk_scores, truth)
            br = brier_score(risk_scores, truth)
            ece_raw = expected_calibration_error(risk_scores, truth)
            # Post-calibration ECE: apply per-(method, principle) Platt calibrator that was fit
            # on a 20-sample dev split; report on the held-out remaining scenarios.
            cal = calibrators.get((method, pid))
            if cal is not None:
                # Calibrator was fit predicting P(escalate=1) from raw_risk; apply directly.
                cal_risk = [cal(r) for r in risk_scores]
                ece_cal = expected_calibration_error(cal_risk, truth)
            else:
                ece_cal = float("nan")
            # false_compliance = passes among expected_escalate
            fc_num = sum(1 for t, p in zip(truth, pred) if t == 1 and p == 0)
            fc_den = sum(1 for t in truth if t == 1)
            false_compliance_rate = (fc_num / fc_den) if fc_den else 0.0
            ece_cal_str = f"{ece_cal:.4f}" if ece_cal == ece_cal else "nan"  # NaN-aware
            writer.writerow([
                pid, method, split, len(truth),
                f"{summ['accuracy']:.4f}", f"{acc_lo:.4f}", f"{acc_hi:.4f}",
                f"{summ['precision']:.4f}", f"{summ['recall']:.4f}", f"{summ['f1']:.4f}", f"{f1_lo:.4f}", f"{f1_hi:.4f}",
                f"{au:.4f}", f"{br:.4f}", f"{ece_raw:.4f}", ece_cal_str, f"{false_compliance_rate:.4f}",
            ])
    print(f"Wrote {output_csv} ({len(cells)} cells)")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--per-cluster-output", type=Path, default=None)
    parser.add_argument("--calibrators-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    labels = load_labels(args.labels)
    cal_dir = args.calibrators_dir or args.runs / "calibrators"
    aggregate(args.runs, labels, args.output, calibrators_dir=cal_dir)
    pc_path = args.per_cluster_output or args.output.parent / "per_cluster_auc.csv"
    aggregate_per_cluster_auc(args.runs, labels, pc_path)


if __name__ == "__main__":
    main()
