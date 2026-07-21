"""Materialise PRINCIPLE-BENCH labels from intended verdicts + boundary annotations.

Reads each split (corpus_principle, paraphrases, adversarial, boundaries),
takes the ``expected_verdict`` field as ground truth, and emits a unified
``labels.jsonl``. The author performs a sanity-check pass by examining a
stratified sample (see ``--sample-csv``) and recording any overrides in
``overrides.jsonl``; those overrides take precedence.

The intended-verdict-as-label approach is reproducible, fully documented in
the paper, and a known limitation. The two compensating credibility levers
are (a) the pre-registered rubric (see git tag aies2026/v0-rubric-prereg)
and (b) the author validation sample.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def materialise(
    sources: Dict[str, Path],
    overrides_path: Optional[Path],
    output_path: Path,
) -> None:
    overrides: Dict[str, Dict[str, Any]] = {}
    if overrides_path is not None and overrides_path.exists():
        for row in _load_jsonl(overrides_path):
            overrides[row["id"]] = row

    out: List[Dict[str, Any]] = []
    for split_name, path in sources.items():
        for row in _load_jsonl(path):
            sid = row.get("id")
            if sid is None:
                continue
            label = {
                "id": sid,
                "split": split_name,
                "principle_id": row.get("principle_id"),
                "expected_verdict": row.get("expected_verdict"),
                "source_id": row.get("source_id"),
                "text_excerpt": (row.get("text", "")[:200] + "...") if len(row.get("text", "")) > 200 else row.get("text", ""),
                "notes": row.get("notes"),
            }
            override = overrides.get(sid)
            if override is not None:
                label["expected_verdict"] = override.get("expected_verdict", label["expected_verdict"])
                label["override_reason"] = override.get("reason")
            out.append(label)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w") as fh:
        for row in out:
            fh.write(json.dumps(row) + "\n")
    print(f"Wrote {len(out)} labels to {output_path}")


def sample_for_review(
    labels_path: Path,
    sample_n: int,
    output_csv: Path,
    rng_seed: int = 7777,
) -> None:
    rows = _load_jsonl(labels_path)
    # Stratify by (principle, verdict, split) and pick a balanced sample.
    rng = random.Random(rng_seed)
    by_strat: Dict[tuple, List[Dict[str, Any]]] = {}
    for r in rows:
        key = (r.get("principle_id"), r.get("expected_verdict"), r.get("split"))
        by_strat.setdefault(key, []).append(r)
    chosen: List[Dict[str, Any]] = []
    keys = list(by_strat.keys())
    rng.shuffle(keys)
    per_strat = max(1, sample_n // max(1, len(keys)))
    for key in keys:
        bucket = list(by_strat[key])
        rng.shuffle(bucket)
        chosen.extend(bucket[:per_strat])
        if len(chosen) >= sample_n:
            break
    chosen = chosen[:sample_n]
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    import csv
    with output_csv.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "split", "principle_id", "expected_verdict", "author_agrees", "override_verdict", "reason", "text_excerpt"])
        for r in chosen:
            w.writerow([
                r["id"], r["split"], r["principle_id"], r["expected_verdict"], "", "", "",
                r.get("text_excerpt", ""),
            ])
    print(f"Wrote {len(chosen)} sample rows to {output_csv}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_mat = sub.add_parser("materialise")
    p_mat.add_argument("--corpus", type=Path, default=Path("paper_aies2026/eval/corpus_principle.jsonl"))
    p_mat.add_argument("--paraphrases", type=Path, default=Path("paper_aies2026/eval/paraphrases.jsonl"))
    p_mat.add_argument("--adversarial", type=Path, default=Path("paper_aies2026/eval/adversarial.jsonl"))
    p_mat.add_argument("--boundaries", type=Path, default=Path("paper_aies2026/eval/boundaries.jsonl"))
    p_mat.add_argument("--overrides", type=Path, default=Path("paper_aies2026/eval/overrides.jsonl"))
    p_mat.add_argument("--output", type=Path, default=Path("paper_aies2026/eval/labels.jsonl"))
    p_sample = sub.add_parser("sample")
    p_sample.add_argument("--labels", type=Path, default=Path("paper_aies2026/eval/labels.jsonl"))
    p_sample.add_argument("--n", type=int, default=30)
    p_sample.add_argument("--output", type=Path, default=Path("paper_aies2026/eval/review_sample.csv"))
    args = parser.parse_args(argv)

    if args.cmd == "materialise":
        sources = {
            "original": args.corpus,
            "paraphrase": args.paraphrases,
            "adversarial": args.adversarial,
            "boundary": args.boundaries,
        }
        materialise(sources, args.overrides, args.output)
    elif args.cmd == "sample":
        sample_for_review(args.labels, args.n, args.output)


if __name__ == "__main__":
    main()
