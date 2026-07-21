"""Render a qualitative attribution-example figure for the paper.

Picks one scenario (configurable), runs the calibrated MiniLM-backed CECA
attribution, and produces a horizontal bar chart of the top-k per-exemplar
counterfactual deltas. The figure is referenced in the paper as the
regulator-demo example: "remove this exemplar and the score moves by X."
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from scrat_core.attribution import explain  # noqa: E402
from scrat_core.embedders import CachingEmbedder, SentenceTransformerEmbedder  # noqa: E402

from scrat_fca_crypto.rules import uk_fca_principles  # noqa: E402


def render(scenario_id: str, corpus_path: Path, out_path: Path, k: int = 8) -> Optional[Path]:
    corpus = [json.loads(line) for line in corpus_path.read_text().splitlines() if line.strip()]
    target = next((s for s in corpus if s.get("id") == scenario_id), None)
    if target is None:
        print(f"scenario {scenario_id} not found in {corpus_path}")
        return None
    principles = uk_fca_principles()
    principle = next((p for p in principles if p.principle_id == target["principle_id"]), None)
    if principle is None:
        print(f"principle {target['principle_id']} not found")
        return None
    embed = CachingEmbedder(SentenceTransformerEmbedder("sentence-transformers/all-MiniLM-L6-v2"))
    report = explain(principle, target["text"], embed)
    top = report.top_k(k=k, by="abs_delta")
    labels = [f"[{c.polarity[:3]}] {c.cluster_id}: {c.exemplar_text[:55]}..." if len(c.exemplar_text) > 55
             else f"[{c.polarity[:3]}] {c.cluster_id}: {c.exemplar_text}" for c in top]
    deltas = [c.delta for c in top]
    colours = ["#55A868" if c.polarity == "positive" else "#C44E52" for c in top]

    fig, ax = plt.subplots(figsize=(9, 0.42 * len(top) + 1.6))
    y = list(range(len(top)))
    ax.barh(y, deltas, color=colours, edgecolor="black")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.axvline(0, color="grey", linewidth=0.5)
    ax.set_xlabel(r"$\Delta s = s_\text{original} - s_{\setminus e}$ (positive: exemplar pushed score up)")
    ax.set_title(
        f"Counterfactual attribution for {scenario_id} ({principle.principle_id})\noverall score s = "
        f"{report.original_overall:.3f}",
        fontsize=10,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    return out_path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--scenario-id", required=True)
    p.add_argument("--corpus", type=Path, default=Path("paper_aies2026/eval/corpus_principle.jsonl"))
    p.add_argument("--out", type=Path, default=Path("paper_aies2026/figures/attribution_example.pdf"))
    p.add_argument("--k", type=int, default=8)
    args = p.parse_args()
    render(args.scenario_id, args.corpus, args.out, args.k)


if __name__ == "__main__":
    main()
