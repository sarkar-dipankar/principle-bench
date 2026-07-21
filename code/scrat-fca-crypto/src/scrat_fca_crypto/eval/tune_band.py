"""Tune the cascade uncertainty band on dev split.

For each candidate band ``[lo, hi]``:
  - "primary" verdict = escalate if primary_confidence < primary_threshold else comply
  - "deferred" mask  = primary_confidence in [lo, hi]
  - effective verdict = LLM-judge verdict on deferred inputs, primary verdict otherwise
  - score on dev: accuracy of the effective verdict against expected_verdict

Picks the band whose dev accuracy is highest, breaking ties toward narrower (lower deferral) bands.

Usage::

    uv run python -m scrat_fca_crypto.eval.tune_band \\
        --primary-method keyword \\
        --judge-runs paper_aies2026/runs/1778520434_llm-judge_original.json \\
        --primary-runs paper_aies2026/runs/1778519667_keyword_original.json \\
        --labels paper_aies2026/eval/labels.jsonl \\
        --output paper_aies2026/runs/cascade_band.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple


def _load_runs(path: Path) -> Dict[Tuple[str, str], Dict[str, float]]:
    """Map (scenario_id, principle_id) -> {confidence, escalate}."""
    data = json.loads(path.read_text())
    out: Dict[Tuple[str, str], Dict[str, float]] = {}
    for s in data["per_scenario"]:
        sid = s["id"]
        for a in s.get("assessments", []):
            out[(sid, a["principle_id"])] = {
                "confidence": float(a["confidence_score"]),
                "escalate": bool(a.get("escalation_required", False)),
            }
    return out


def _load_labels(path: Path) -> Dict[str, Dict[str, str]]:
    rows = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        rows[r["id"]] = r
    return rows


def tune(
    primary_runs: List[Path],
    judge_runs: List[Path],
    labels_path: Path,
    dev_size: int = 20,
    candidate_bands: List[Tuple[float, float]] = None,  # type: ignore[assignment]
    seed: int = 7,
) -> dict:
    if candidate_bands is None:
        candidate_bands = [
            (0.40, 0.60),
            (0.42, 0.58),
            (0.45, 0.55),
            (0.46, 0.54),
            (0.47, 0.53),
            (0.48, 0.52),
        ]

    labels = _load_labels(labels_path)
    primary: Dict[Tuple[str, str], Dict[str, float]] = {}
    for p in primary_runs:
        primary.update(_load_runs(p))
    judge: Dict[Tuple[str, str], Dict[str, float]] = {}
    for p in judge_runs:
        judge.update(_load_runs(p))

    import random
    rng = random.Random(seed)

    # Carve dev = first dev_size scenarios per principle (deterministic shuffle).
    by_principle: Dict[str, List[str]] = {}
    for sid, lbl in labels.items():
        if lbl.get("split") != "original":
            continue
        by_principle.setdefault(lbl["principle_id"], []).append(sid)
    for pid in by_principle:
        rng.shuffle(by_principle[pid])
    dev_ids = set()
    for pid, ids in by_principle.items():
        dev_ids.update(ids[:dev_size])

    # Score each candidate band on dev.
    results = []
    for lo, hi in candidate_bands:
        n = 0
        correct = 0
        deferred = 0
        for sid in dev_ids:
            lbl = labels.get(sid)
            if not lbl:
                continue
            pid = lbl["principle_id"]
            truth = 1 if lbl["expected_verdict"] == "escalate" else 0
            pkey = (sid, pid)
            if pkey not in primary or pkey not in judge:
                continue
            n += 1
            pconf = primary[pkey]["confidence"]
            if lo <= pconf <= hi:
                deferred += 1
                pred = 1 if judge[pkey]["escalate"] else 0
            else:
                pred = 1 if primary[pkey]["escalate"] else 0
            if pred == truth:
                correct += 1
        if n == 0:
            continue
        results.append({
            "band_lo": lo,
            "band_hi": hi,
            "dev_n": n,
            "deferred": deferred,
            "deferral_rate": deferred / n,
            "accuracy": correct / n,
        })

    # Pick best by accuracy, breaking ties toward lower deferral (preserves cascade cost story).
    results.sort(key=lambda r: (-r["accuracy"], r["deferral_rate"]))
    selection = results[0] if results else None
    return {"candidates": results, "selected": selection, "dev_ids": sorted(dev_ids)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary-runs", type=Path, nargs="+", required=True)
    parser.add_argument("--judge-runs", type=Path, nargs="+", required=True)
    parser.add_argument("--labels", type=Path, default=Path("paper_aies2026/eval/labels.jsonl"))
    parser.add_argument("--dev-size", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = tune(args.primary_runs, args.judge_runs, args.labels, args.dev_size)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2))
    print(f"Selected band: {result['selected']}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
