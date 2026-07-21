"""PRINCIPLE-BENCH evaluation runner.

Runs a single method against a corpus split and persists per-scenario
results to JSON for downstream metric computation.

Usage::

    uv run python -m scrat_fca_crypto.eval.runner \\
        --method minilm \\
        --corpus paper_aies2026/eval/corpus_principle.jsonl \\
        --output paper_aies2026/runs/

Methods: keyword | minilm | bge | ollama-embed | llm-judge | cascade
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from scrat_core.attribution import explain as attribution_explain
from scrat_core.calibration import load_calibrator
from scrat_core.cascade import CascadeAssessor
from scrat_core.embedders import (
    CachingEmbedder,
    KeywordEmbedder,
    OllamaEmbedder,
    SentenceTransformerEmbedder,
)
from scrat_core.llm_judge import LLMJudgeAssessor, OllamaChatJudge
from scrat_core.principle_engine import PrincipleAssessor
from scrat_core.types import Principle, PrincipleAssessment

from scrat_fca_crypto.rules import uk_fca_principles


_KEYWORD_CLUSTER_ORDER = [
    "fee_clarity",
    "risk_balance",
    "language_accessibility",
    "presentation_fairness",
    "loss_capacity",
    "fee_fairness",
    "appropriateness",
    "ongoing_duty",
]

_KEYWORD_POS_WORDS = {
    "fee_clarity": ["fees", "disclosed", "prominent", "transparent", "clear", "explained"],
    "risk_balance": ["risks", "benefits", "equally", "balanced", "downsides", "potential"],
    "language_accessibility": ["plain", "jargon", "free", "understand", "audience", "specialist"],
    "presentation_fairness": ["fair", "picture", "misleading", "comparisons", "accurate", "honest"],
    "loss_capacity": ["absorb", "total", "loss", "appropriate", "means", "afford"],
    "fee_fairness": ["proportionate", "service", "clearly", "explained", "fair", "value"],
    "appropriateness": ["knowledge", "experience", "match", "suitability", "assessment", "fit"],
    "ongoing_duty": ["monitors", "outcomes", "ongoing", "support", "follow", "review"],
}
_KEYWORD_NEG_WORDS = {
    "fee_clarity": ["buried", "footnotes", "vague", "hidden", "obscures", "unclear"],
    "risk_balance": ["upside", "highlighted", "omitted", "minimized", "downplayed", "ignored"],
    "language_accessibility": ["dense", "technical", "complex", "unexplained", "jargon"],
    "presentation_fairness": ["cherry", "picked", "misleading", "exaggerated", "biased"],
    "loss_capacity": ["cannot", "exceeds", "unaffordable", "unsuitable", "beyond"],
    "fee_fairness": ["excessive", "hidden", "obscures", "unclear", "deceptive"],
    "appropriateness": ["unsuitable", "mismatch", "unsuited", "inappropriate", "novice"],
    "ongoing_duty": ["abandoned", "neglected", "ignored", "no-followup", "unsupported"],
}


def make_keyword_embedder() -> KeywordEmbedder:
    return KeywordEmbedder(
        cluster_order=_KEYWORD_CLUSTER_ORDER,
        positive_words=_KEYWORD_POS_WORDS,
        negative_words=_KEYWORD_NEG_WORDS,
    )


def make_embedder(method: str, cache_dir: str = ".cache") -> Callable[[str], List[float]]:
    if method == "keyword":
        return CachingEmbedder(make_keyword_embedder(), model_id="keyword-cluster-v1", cache_dir=cache_dir)
    if method == "minilm":
        inner = SentenceTransformerEmbedder("sentence-transformers/all-MiniLM-L6-v2")
        return CachingEmbedder(inner, model_id="st:all-MiniLM-L6-v2", cache_dir=cache_dir)
    if method == "bge":
        inner = SentenceTransformerEmbedder("BAAI/bge-base-en-v1.5")
        return CachingEmbedder(inner, model_id="st:bge-base-en-v1.5", cache_dir=cache_dir)
    if method == "ollama-embed":
        model_id = os.environ.get("OLLAMA_EMBED_MODEL", "mxbai-embed-large")
        inner = OllamaEmbedder(model_id=model_id)
        return CachingEmbedder(inner, model_id=f"ollama:{model_id}", cache_dir=cache_dir)
    raise ValueError(f"Unknown embedder method: {method}")


def load_principles(jurisdiction: str = "uk_fca") -> List[Principle]:
    if jurisdiction == "uk_fca":
        return uk_fca_principles()
    raise ValueError(f"Unknown jurisdiction: {jurisdiction}")


def load_corpus(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            rows.append(json.loads(line))
    return rows


def serialize_assessment(a: PrincipleAssessment) -> Dict[str, Any]:
    return {
        "principle_id": a.principle_id,
        "confidence_score": a.confidence_score,
        "escalation_required": a.escalation_required,
        "regulation_id": a.regulation_id,
        "cluster_assessments": [
            {
                "cluster_id": c.cluster_id,
                "name": c.name,
                "confidence_score": c.confidence_score,
                "avg_positive_sim": c.avg_positive_sim,
                "avg_negative_sim": c.avg_negative_sim,
                "exemplars_matched": c.exemplars_matched,
            }
            for c in a.cluster_assessments
        ],
        "human_review_reason": a.human_review_reason,
    }


def run_method(
    method: str,
    principles: List[Principle],
    corpus: List[Dict[str, Any]],
    *,
    cache_dir: str = ".cache",
    trace_dir: Optional[Path] = None,
    with_attribution: bool = False,
    concurrency: int = 4,
) -> Dict[str, Any]:
    """Run a single method against the corpus. Returns the results document."""
    started = time.time()

    if method in {"keyword", "minilm", "bge", "ollama-embed"}:
        embedder = make_embedder(method, cache_dir=cache_dir)
        assessor: Any = PrincipleAssessor(principles, embedder=embedder)
    elif method == "llm-judge":
        embedder = None  # type: ignore[assignment]
        judge = OllamaChatJudge(
            model_id=os.environ.get("OLLAMA_JUDGE_MODEL", "gpt-oss:120b-cloud"),
            trace_dir=trace_dir,
        )
        assessor = LLMJudgeAssessor(principles, judge=judge)
    elif method == "cascade":
        # Cascade uses the keyword primary (widest raw-score range across the
        # embedders, and the highest AUC: 0.70-0.81). This makes the
        # uncertainty band meaningful — MiniLM/BGE scores cluster too tightly
        # near 0.5 for any band-based deferral logic to work.
        primary_method = os.environ.get("CASCADE_PRIMARY", "keyword")
        primary_embedder = make_embedder(primary_method, cache_dir=cache_dir)
        primary = PrincipleAssessor(principles, embedder=primary_embedder)
        judge = OllamaChatJudge(
            model_id=os.environ.get("OLLAMA_JUDGE_MODEL", "gpt-oss:120b-cloud"),
            trace_dir=trace_dir,
        )
        fallback = LLMJudgeAssessor(principles, judge=judge)
        # Band tuned on dev split via tune_band.py; see paper_aies2026/runs/cascade_band.json.
        band_lo = float(os.environ.get("CASCADE_BAND_LO", "0.40"))
        band_hi = float(os.environ.get("CASCADE_BAND_HI", "0.60"))
        assessor = CascadeAssessor(
            primary=primary,
            fallback=fallback,
            default_band=(band_lo, band_hi),
        )
        embedder = primary_embedder
    else:
        raise ValueError(f"Unknown method: {method}")

    def _process_one(row: Dict[str, Any]) -> Dict[str, Any]:
        sid = row.get("id") or row.get("scenario_id") or ""
        text = row.get("text") or row.get("promotion_text") or ""
        t0 = time.time()
        try:
            assessments = assessor.assess(text)
        except Exception as exc:  # noqa: BLE001
            return {"id": sid, "error": f"{type(exc).__name__}: {exc}", "latency_s": time.time() - t0}
        latency = time.time() - t0
        payload: Dict[str, Any] = {
            "id": sid,
            "latency_s": latency,
            "assessments": [serialize_assessment(a) for a in assessments],
        }
        if with_attribution and method in {"keyword", "minilm", "bge", "ollama-embed"}:
            attributions = []
            for principle in principles:
                report = attribution_explain(principle, text, embedder)  # type: ignore[arg-type]
                attributions.append(
                    {
                        "principle_id": report.principle_id,
                        "original_overall": report.original_overall,
                        "top": [
                            {
                                "cluster_id": c.cluster_id,
                                "exemplar_text": c.exemplar_text,
                                "polarity": c.polarity,
                                "delta": c.delta,
                                "counterfactual_overall": c.counterfactual_overall,
                            }
                            for c in report.top_k(k=5, by="abs_delta")
                        ],
                    }
                )
            payload["attributions"] = attributions
        return payload

    # Parallelise for LLM-judge / cascade where the bottleneck is network I/O.
    parallel = method in {"llm-judge", "cascade"} and concurrency > 1
    per_scenario: List[Dict[str, Any]] = []
    if parallel:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            future_to_id = {pool.submit(_process_one, row): row.get("id") for row in corpus}
            results_by_id: Dict[str, Dict[str, Any]] = {}
            for fut in as_completed(future_to_id):
                payload = fut.result()
                results_by_id[payload["id"]] = payload
            for row in corpus:
                sid = row.get("id") or row.get("scenario_id") or ""
                if sid in results_by_id:
                    per_scenario.append(results_by_id[sid])
    else:
        for row in corpus:
            per_scenario.append(_process_one(row))

    summary: Dict[str, Any] = {
        "method": method,
        "n_scenarios": len(corpus),
        "principles": [p.principle_id for p in principles],
        "wall_time_s": time.time() - started,
        "per_scenario": per_scenario,
    }
    if method == "cascade" and hasattr(assessor, "decisions"):
        decs = assessor.decisions  # type: ignore[attr-defined]
        summary["cascade_deferral_rate"] = (sum(1 for d in decs if d.used_llm) / len(decs)) if decs else 0.0
        summary["cascade_n_deferred"] = sum(1 for d in decs if d.used_llm)
        summary["cascade_n_total"] = len(decs)
        summary["cascade_band"] = list(getattr(assessor, "default_band", (None, None)))
    return summary


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="PRINCIPLE-BENCH evaluation runner")
    parser.add_argument("--method", required=True, choices=["keyword", "minilm", "bge", "ollama-embed", "llm-judge", "cascade"])
    parser.add_argument("--corpus", required=True, type=Path, help="Path to corpus JSONL file")
    parser.add_argument("--output-dir", type=Path, default=Path("paper_aies2026/runs"))
    parser.add_argument("--cache-dir", type=str, default=".cache")
    parser.add_argument("--trace-dir", type=Path, default=None)
    parser.add_argument("--with-attribution", action="store_true")
    parser.add_argument("--split", type=str, default="original")
    parser.add_argument("--jurisdiction", type=str, default="uk_fca")
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args(argv)

    principles = load_principles(args.jurisdiction)
    corpus = load_corpus(args.corpus)
    results = run_method(
        args.method,
        principles,
        corpus,
        cache_dir=args.cache_dir,
        trace_dir=args.trace_dir,
        with_attribution=args.with_attribution,
        concurrency=args.concurrency,
    )
    results["split"] = args.split
    results["corpus_path"] = str(args.corpus)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    out_path = args.output_dir / f"{ts}_{args.method}_{args.split}.json"
    out_path.write_text(json.dumps(results, indent=2))
    print(f"Wrote {out_path} ({results['n_scenarios']} scenarios, {results['wall_time_s']:.2f}s wall)")


if __name__ == "__main__":
    main()
