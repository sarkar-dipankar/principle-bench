"""Attribution-faithfulness test.

For each test-split scenario:
  1. Compute the CECA attribution report.
  2. Identify the **top-impact exemplar** (largest |Δ|) and a **random control
     exemplar** sampled from the same principle's exemplar set.
  3. Re-run the assessor with each removed and record whether the verdict
     (escalate / comply) flipped.

The faithfulness claim is: removing the top-attributed exemplar flips the
verdict significantly more often than removing a random exemplar. We report
the difference with a bootstrap 95% CI. This is a real Lipton-style
faithfulness measure, replacing the previous "differentiable through averages"
tautology in §4.3.

Usage::

    uv run python -m scrat_fca_crypto.eval.faithfulness \\
        --corpus paper_aies2026/eval/corpus_principle.jsonl \\
        --output paper_aies2026/runs/faithfulness.json
"""

from __future__ import annotations

import argparse
import json
import random
from copy import deepcopy
from pathlib import Path
from typing import Callable, Dict, List, Optional

from scrat_core.attribution import explain
from scrat_core.embedders import CachingEmbedder, SentenceTransformerEmbedder
from scrat_core.principle_engine import PrincipleAssessor
from scrat_core.types import ExemplarCluster, Principle

from scrat_fca_crypto.eval.runner import make_embedder
from scrat_fca_crypto.eval.stats import bootstrap_ci
from scrat_fca_crypto.rules import uk_fca_principles


def _principle_with_exemplar_removed(
    principle: Principle, cluster_id: str, polarity: str, text: str
) -> Principle:
    new_clusters: List[ExemplarCluster] = []
    for c in principle.clusters:
        if c.cluster_id != cluster_id:
            new_clusters.append(c)
            continue
        pos = list(c.positive_exemplars)
        neg = list(c.negative_exemplars)
        if polarity == "positive" and text in pos:
            pos = [e for e in pos if e != text]
        elif polarity == "negative" and text in neg:
            neg = [e for e in neg if e != text]
        new_clusters.append(
            ExemplarCluster(
                cluster_id=c.cluster_id,
                name=c.name,
                positive_exemplars=pos,
                negative_exemplars=neg,
                weight=c.weight,
            )
        )
    return Principle(
        principle_id=principle.principle_id,
        text=principle.text,
        jurisdiction=principle.jurisdiction,
        jurisdiction_type=principle.jurisdiction_type,
        clusters=new_clusters,
        escalation_threshold=principle.escalation_threshold,
        source=principle.source,
    )


def run_faithfulness(
    corpus: List[Dict[str, object]],
    embedder: Callable[[str], List[float]],
    principles: List[Principle],
    rng_seed: int = 13,
) -> Dict[str, object]:
    rng = random.Random(rng_seed)
    by_pid = {p.principle_id: p for p in principles}

    flips_top: List[int] = []
    flips_random: List[int] = []
    score_deltas_top: List[float] = []
    score_deltas_random: List[float] = []

    base_assessor = PrincipleAssessor(principles, embedder=embedder)
    for row in corpus:
        text = str(row["text"])
        target_pid = str(row["principle_id"])
        principle = by_pid.get(target_pid)
        if principle is None:
            continue

        # Baseline assessment.
        baseline = base_assessor.assess(text)
        baseline_a = next((a for a in baseline if a.principle_id == target_pid), None)
        if baseline_a is None:
            continue
        baseline_verdict = baseline_a.escalation_required
        baseline_score = baseline_a.confidence_score

        # Attribution report on the original principle.
        report = explain(principle, text, embedder)
        if not report.contributions:
            continue
        top = max(report.contributions, key=lambda c: abs(c.delta))

        # Random control exemplar (must be different from top).
        candidates = [c for c in report.contributions if not (
            c.cluster_id == top.cluster_id and c.exemplar_text == top.exemplar_text
        )]
        if not candidates:
            continue
        ctrl = rng.choice(candidates)

        for tag, contrib, store_flips, store_deltas in (
            ("top", top, flips_top, score_deltas_top),
            ("ctrl", ctrl, flips_random, score_deltas_random),
        ):
            modified = _principle_with_exemplar_removed(
                principle, contrib.cluster_id, contrib.polarity, contrib.exemplar_text
            )
            modified_assessor = PrincipleAssessor([modified], embedder=embedder)
            modified_a = modified_assessor.assess(text)[0]
            store_flips.append(1 if modified_a.escalation_required != baseline_verdict else 0)
            store_deltas.append(abs(baseline_score - modified_a.confidence_score))

    flip_rate_top = sum(flips_top) / len(flips_top) if flips_top else 0.0
    flip_rate_rand = sum(flips_random) / len(flips_random) if flips_random else 0.0
    delta_top_mean = sum(score_deltas_top) / len(score_deltas_top) if score_deltas_top else 0.0
    delta_rand_mean = sum(score_deltas_random) / len(score_deltas_random) if score_deltas_random else 0.0

    _, lo_top, hi_top = bootstrap_ci(flips_top, n_resamples=5000) if flips_top else (0, 0, 0)
    _, lo_rand, hi_rand = bootstrap_ci(flips_random, n_resamples=5000) if flips_random else (0, 0, 0)

    gap = flip_rate_top - flip_rate_rand
    return {
        "n_scenarios": len(flips_top),
        "flip_rate_top_attributed": flip_rate_top,
        "flip_rate_top_attributed_ci": [lo_top, hi_top],
        "flip_rate_random_exemplar": flip_rate_rand,
        "flip_rate_random_exemplar_ci": [lo_rand, hi_rand],
        "flip_rate_gap": gap,
        "score_delta_mean_top": delta_top_mean,
        "score_delta_mean_random": delta_rand_mean,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path("paper_aies2026/eval/corpus_principle.jsonl"))
    parser.add_argument("--method", type=str, default="minilm", help="Embedder for CECA")
    parser.add_argument("--output", type=Path, default=Path("paper_aies2026/runs/faithfulness.json"))
    parser.add_argument("--jurisdiction", type=str, default="uk_fca")
    parser.add_argument("--rng-seed", type=int, default=13)
    args = parser.parse_args()

    corpus = [json.loads(line) for line in args.corpus.read_text().splitlines() if line.strip()]
    principles = uk_fca_principles()
    embedder = make_embedder(args.method)

    result = run_faithfulness(corpus, embedder, principles, rng_seed=args.rng_seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
