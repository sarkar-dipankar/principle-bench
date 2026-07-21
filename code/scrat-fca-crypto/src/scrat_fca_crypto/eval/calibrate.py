"""Fit Platt calibrators per (method, principle) from a dev-split run.

Usage::

    uv run python -m scrat_fca_crypto.eval.calibrate \\
        --runs paper_aies2026/runs \\
        --labels paper_aies2026/eval/labels.jsonl \\
        --output paper_aies2026/runs/calibrators \\
        --dev-fraction 0.2

Reads the original-split run for each method, carves a deterministic
fraction as dev, fits a Platt calibrator on (raw_score, expected_escalate),
and persists the coefficients as JSON. The cascade and metric scripts can
then load these for downstream calibration.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from scrat_core.calibration import (
    PlattCalibrator,
    expected_calibration_error,
    save_calibrator,
)

from scrat_fca_crypto.eval.metrics import load_labels


def fit_calibrators(
    runs_dir: Path,
    labels: Dict[str, dict],
    out_dir: Path,
    dev_fraction: float = 0.2,
    seed: int = 7,
) -> None:
    import random

    out_dir.mkdir(parents=True, exist_ok=True)
    # Collect raw scores per (method, principle) on the original split.
    rows: Dict[tuple, List[tuple]] = defaultdict(list)
    for path in sorted(runs_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        if data.get("split") != "original":
            continue
        method = data.get("method")
        if not method:
            continue
        for scen in data.get("per_scenario", []):
            sid = scen.get("id")
            lbl = labels.get(sid)
            if not lbl:
                continue
            label_principle = lbl.get("principle_id")
            verdict = lbl.get("expected_verdict")
            truth = 1 if verdict == "escalate" else 0 if verdict == "comply" else None
            if truth is None:
                continue
            for a in scen.get("assessments", []):
                pid = a.get("principle_id")
                if label_principle and pid != label_principle:
                    continue
                # Calibrator predicts P(escalate) given raw confidence.
                rows[(method, pid)].append((float(a["confidence_score"]), truth))

    rng = random.Random(seed)
    summary: List[dict] = []
    for (method, pid), pairs in rows.items():
        rng.shuffle(pairs)
        n_dev = max(8, int(len(pairs) * dev_fraction))
        dev_pairs = pairs[:n_dev]
        # We're calibrating to predict P(escalate=1), so invert confidence: raw_risk = 1 - confidence_score.
        xs = [1.0 - p[0] for p in dev_pairs]
        ys = [p[1] for p in dev_pairs]
        cal = PlattCalibrator.fit(xs, ys)
        out_path = out_dir / f"platt_{method}_{pid}.json"
        save_calibrator(cal, out_path)
        # Report dev-set ECE before / after.
        before = expected_calibration_error(xs, ys)
        cal_xs = cal.predict_proba(xs)
        after = expected_calibration_error(cal_xs, ys)
        summary.append({
            "method": method,
            "principle_id": pid,
            "a": cal.a, "b": cal.b,
            "dev_n": n_dev,
            "ece_before": before, "ece_after": after,
            "path": str(out_path),
        })
        print(f"[cal] {method} {pid}: a={cal.a:.3f} b={cal.b:.3f} dev_n={n_dev} ECE {before:.3f} -> {after:.3f}")

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--dev-fraction", type=float, default=0.2)
    args = p.parse_args()
    labels = load_labels(args.labels)
    fit_calibrators(args.runs, labels, args.output, dev_fraction=args.dev_fraction)


if __name__ == "__main__":
    main()
