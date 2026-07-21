"""Compute inter-judge Cohen's kappa between two LLM-judge runs.

Pairs each scenario+principle from the first judge with the same key from
the second judge; treats each as a binary annotation (escalate / comply).

Usage::

    uv run python -m scrat_fca_crypto.eval.compute_judge_agreement \\
        --judge-a paper_aies2026/runs/<...>_llm-judge_original.json \\
        --judge-b paper_aies2026/runs/<...>_llm-judge_original_judge2.json \\
        --split-name original \\
        --output paper_aies2026/runs/judge_agreement.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Dict, List, Tuple

from scrat_fca_crypto.eval.stats import cohens_kappa


def _load_run(path: Path) -> Dict[Tuple[str, str], int]:
    """Return {(scenario_id, principle_id): 1 if escalate else 0}."""
    data = json.loads(path.read_text())
    out: Dict[Tuple[str, str], int] = {}
    for s in data.get("per_scenario", []):
        sid = s.get("id")
        for a in s.get("assessments", []):
            pid = a.get("principle_id")
            if not pid:
                continue
            out[(sid, pid)] = 1 if a.get("escalation_required") else 0
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="append", nargs=3, metavar=("SPLIT", "JUDGE_A", "JUDGE_B"),
                        help="Triplet (split_name judge_a_path judge_b_path); repeatable", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows = []
    for split, ja, jb in args.pair:
        run_a = _load_run(Path(ja))
        run_b = _load_run(Path(jb))
        # Bucket by principle.
        by_pid_a: Dict[str, List[int]] = {}
        by_pid_b: Dict[str, List[int]] = {}
        common_keys = set(run_a) & set(run_b)
        for sid, pid in sorted(common_keys):
            by_pid_a.setdefault(pid, []).append(run_a[(sid, pid)])
            by_pid_b.setdefault(pid, []).append(run_b[(sid, pid)])
        for pid in sorted(by_pid_a):
            k = cohens_kappa(by_pid_a[pid], by_pid_b[pid])
            n = len(by_pid_a[pid])
            agree = sum(1 for a, b in zip(by_pid_a[pid], by_pid_b[pid]) if a == b) / n if n else 0.0
            rows.append({"split": split, "principle_id": pid, "n": n, "kappa": k, "raw_agreement": agree})

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["split", "principle_id", "n", "kappa", "raw_agreement"])
        w.writeheader()
        for r in rows:
            r["kappa"] = f"{r['kappa']:.3f}"
            r["raw_agreement"] = f"{r['raw_agreement']:.3f}"
            w.writerow(r)
    print(f"Wrote {args.output} ({len(rows)} rows)")
    for r in rows:
        print(f"  {r['split']:14s} {r['principle_id']:42s} n={r['n']:3d} kappa={r['kappa']} agree={r['raw_agreement']}")


if __name__ == "__main__":
    main()
