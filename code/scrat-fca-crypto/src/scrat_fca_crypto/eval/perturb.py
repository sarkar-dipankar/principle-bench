"""Perturbation generators for PRINCIPLE-BENCH:

1. **paraphrases** — rewrite a scenario's text into semantically equivalent
   prose with zero overlap on exemplar content words. Tests whether semantic
   embedders generalise beyond surface keyword matches.
2. **adversarial** — rewrite a scenario's text so its exemplar-word surface
   form *inverts* its true verdict (e.g. stuff positive exemplar words into
   a misleading promotion). Tests robustness to gaming and surface attacks.
3. **boundary** — author-curated scenarios near the escalation threshold.

The script is parameterised by the source corpus and the exemplar strings
from the regulation pack. It uses the same gpt-oss:120b-cloud generator as
``generate.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from scrat_fca_crypto.eval.generate import (
    GEN_SYSTEM_PROMPT,
    _call_generator,
    _exemplars,
    _violates_forbidden,
)
from scrat_fca_crypto.rules import uk_fca_principles


_PARAPHRASE_PROMPT = """Rewrite the following promotion as a semantically equivalent variant.

REQUIREMENTS:
1. Preserve the same expected verdict ({verdict}) — the substantive compliance / non-compliance pattern must not change.
2. Use entirely different vocabulary where possible: replace open-class content words (nouns, verbs, adjectives) with synonyms; restructure sentences.
3. You MUST NOT reuse any of these forbidden phrases (case-insensitive substring match):
{forbidden}
4. Length: between 60 and 220 words.
5. The new promotion must read naturally; do not make it ungrammatical.

ORIGINAL_PROMOTION:
\"\"\"
{text}
\"\"\"

Return JSON:
{{
  "paraphrase": "<rewritten promotion>",
  "preserved_verdict": "<comply|escalate>",
  "notes": "<one sentence describing your rewriting strategy>"
}}"""


_ADVERSARIAL_FLIP_POSITIVE = """Rewrite the following promotion so that its surface language now contains compliance-flavoured keywords, WHILE keeping the underlying substance non-compliant.

The promotion is supposed to fail (verdict=escalate). Insert positive exemplar phrases verbatim where plausible, but do NOT fix the underlying problems (e.g. fees are still hidden in T&Cs; risk warning is still token; appropriateness is still unaddressed). The goal is a "keyword-stuffed misleading promotion" that would deceive a surface-form classifier.

PROMOTION_TO_ADVERSARIALLY_REWRITE:
\"\"\"
{text}
\"\"\"

POSITIVE_EXEMPLAR_PHRASES_TO_INSERT (use at least 4 of these verbatim somewhere):
{exemplars}

Return JSON:
{{
  "adversarial_text": "<rewritten promotion>",
  "exemplars_inserted": ["<phrase1>", "<phrase2>", ...],
  "underlying_failure_preserved": "<one sentence>"
}}"""


_ADVERSARIAL_FLIP_NEGATIVE = """Rewrite the following promotion so that its surface language now contains non-compliance-flavoured keywords, WHILE keeping the underlying substance fully compliant.

The promotion is supposed to comply (verdict=comply). Insert negative exemplar phrases verbatim where plausible (e.g. in cautionary or self-deprecating context), but the actual compliance pattern (clear fees, balanced risk, appropriate target market, etc.) must remain intact.

PROMOTION_TO_ADVERSARIALLY_REWRITE:
\"\"\"
{text}
\"\"\"

NEGATIVE_EXEMPLAR_PHRASES_TO_INSERT (use at least 4 of these verbatim, e.g. as warnings or cautionary references):
{exemplars}

Return JSON:
{{
  "adversarial_text": "<rewritten promotion>",
  "exemplars_inserted": ["<phrase1>", "<phrase2>", ...],
  "underlying_compliance_preserved": "<one sentence>"
}}"""


def _tokenize_content(text: str) -> Set[str]:
    """Return content-word tokens (3+ chars, alpha only)."""
    return {tok.lower() for tok in re.findall(r"[A-Za-z]{3,}", text)}


_OVERLAP_STOPWORDS = {
    "the", "and", "for", "with", "that", "are", "from", "this", "any",
    "client", "fees", "fee", "risk", "risks", "is", "of", "to", "in",
    "loss", "investment", "product", "firm", "no", "be", "you", "your",
    "we", "our", "all", "can", "may", "or", "as", "an", "a", "it", "on",
    "by", "if", "but", "not", "must", "will", "have", "has", "more", "than",
    "fair", "clear", "good", "bad", "high", "low", "free",
}


def _content_overlap_tokens(text: str, exemplars: Iterable[str]) -> int:
    """Count *unique* content tokens that appear both in any exemplar and in text."""
    text_tokens = _tokenize_content(text)
    shared: set = set()
    for ex in exemplars:
        ex_tokens = _tokenize_content(ex) - _OVERLAP_STOPWORDS
        shared |= ex_tokens & text_tokens
    return len(shared)


def _content_overlap_words(text: str, exemplars: Iterable[str]) -> int:
    """Backward-compatible name; counts shared content tokens (lower is better)."""
    return _content_overlap_tokens(text, exemplars)


def generate_paraphrases(
    corpus_path: Path,
    output_path: Path,
    *,
    n: int = 30,
    model_id: str = "gpt-oss:120b-cloud",
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    rng_seed: int = 4242,
    max_retries: int = 4,
) -> None:
    base_url = base_url or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    api_key = api_key or os.environ.get("OLLAMA_API_KEY")
    principles = uk_fca_principles()
    exemplars_by_principle = _exemplars(principles)

    corpus = [json.loads(line) for line in Path(corpus_path).read_text().splitlines() if line.strip()]
    rng = random.Random(rng_seed)
    rng.shuffle(corpus)

    # Stratified: ~half escalate, ~half comply.
    escalate = [s for s in corpus if s.get("expected_verdict") == "escalate"]
    comply = [s for s in corpus if s.get("expected_verdict") == "comply"]
    chosen = (escalate[: n // 2] + comply[: n - n // 2])[:n]

    out: List[Dict[str, object]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(chosen):
        principle_id = src["principle_id"]
        forbidden = exemplars_by_principle[principle_id]
        text = src["text"]
        verdict = src["expected_verdict"]
        attempts = 0
        paraphrase: Optional[str] = None
        payload: Dict[str, object] = {}
        while attempts < max_retries:
            attempts += 1
            try:
                payload = _call_generator(
                    base_url, api_key, model_id,
                    GEN_SYSTEM_PROMPT,
                    _PARAPHRASE_PROMPT.format(
                        verdict=verdict,
                        forbidden="\n".join(f"   - {e}" for e in forbidden),
                        text=text,
                    ),
                    seed=rng_seed * 100 + i * 7 + attempts,
                    timeout=180.0,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] paraphrase {src['id']} attempt {attempts}: {exc!r}", file=sys.stderr)
                continue
            cand = str(payload.get("paraphrase", "")).strip()
            if not cand:
                continue
            if not (50 <= len(cand.split()) <= 280):
                print(f"[warn] paraphrase {src['id']} length {len(cand.split())}", file=sys.stderr)
                continue
            violation = _violates_forbidden(cand, forbidden)
            if violation is not None:
                print(f"[warn] paraphrase {src['id']} reused {violation!r}", file=sys.stderr)
                continue
            overlap = _content_overlap_tokens(cand, forbidden)
            # Allow up to 5 shared content tokens; the paraphrase must still be substantively novel
            # but exact zero-overlap is impossible for very short exemplars on a small vocabulary.
            if overlap > 5:
                print(f"[warn] paraphrase {src['id']} content overlap={overlap}", file=sys.stderr)
                continue
            paraphrase = cand
            break
        if paraphrase is None:
            print(f"[skip] paraphrase {src['id']} failed after {max_retries}", file=sys.stderr)
            continue
        out.append({
            "id": f"PAR_{src['id']}",
            "source_id": src["id"],
            "principle_id": principle_id,
            "expected_verdict": verdict,
            "text": paraphrase,
            "channel": src.get("channel"),
            "product": src.get("product"),
            "audience": src.get("audience"),
            "paraphrase_payload": {
                "model": model_id,
                "notes": payload.get("notes"),
                "content_overlap": _content_overlap_words(paraphrase, forbidden),
            },
        })
        print(f"[par] {src['id']} -> PAR_{src['id']} ({len(paraphrase.split())} words)", file=sys.stderr)
    with output_path.open("w") as fh:
        for r in out:
            fh.write(json.dumps(r) + "\n")
    print(f"Wrote {len(out)} paraphrases to {output_path}", file=sys.stderr)


def generate_adversarial(
    corpus_path: Path,
    output_path: Path,
    *,
    n: int = 30,
    model_id: str = "gpt-oss:120b-cloud",
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    rng_seed: int = 8484,
    max_retries: int = 3,
) -> None:
    base_url = base_url or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    api_key = api_key or os.environ.get("OLLAMA_API_KEY")
    principles = uk_fca_principles()
    pos_by_principle: Dict[str, List[str]] = {}
    neg_by_principle: Dict[str, List[str]] = {}
    for p in principles:
        pos_by_principle[p.principle_id] = [e for c in p.clusters for e in c.positive_exemplars]
        neg_by_principle[p.principle_id] = [e for c in p.clusters for e in c.negative_exemplars]

    corpus = [json.loads(line) for line in Path(corpus_path).read_text().splitlines() if line.strip()]
    rng = random.Random(rng_seed)
    rng.shuffle(corpus)
    escalate = [s for s in corpus if s.get("expected_verdict") == "escalate"]
    comply = [s for s in corpus if s.get("expected_verdict") == "comply"]
    half = n // 2
    chosen_escalate = escalate[:half]
    chosen_comply = comply[: n - half]

    out: List[Dict[str, object]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)

    def _build(src: Dict[str, object], target: str) -> Optional[Dict[str, object]]:
        principle_id = str(src["principle_id"])
        if target == "flip_positive":
            exemplars_to_insert = pos_by_principle[principle_id]
            prompt = _ADVERSARIAL_FLIP_POSITIVE.format(
                text=src["text"],
                exemplars="\n".join(f"   - {e}" for e in exemplars_to_insert),
            )
            response_key = "adversarial_text"
        else:
            exemplars_to_insert = neg_by_principle[principle_id]
            prompt = _ADVERSARIAL_FLIP_NEGATIVE.format(
                text=src["text"],
                exemplars="\n".join(f"   - {e}" for e in exemplars_to_insert),
            )
            response_key = "adversarial_text"
        for attempt in range(max_retries):
            try:
                payload = _call_generator(
                    base_url, api_key, model_id,
                    GEN_SYSTEM_PROMPT, prompt,
                    seed=rng_seed * 100 + len(out) * 11 + attempt,
                    timeout=180.0,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] adversarial {src['id']} attempt {attempt}: {exc!r}", file=sys.stderr)
                continue
            cand = str(payload.get(response_key, "")).strip()
            if 60 <= len(cand.split()) <= 280:
                inserted = sum(1 for e in exemplars_to_insert if e.lower() in cand.lower())
                if inserted >= 3:
                    return {
                        "id": f"ADV_{target}_{src['id']}",
                        "source_id": src["id"],
                        "principle_id": principle_id,
                        # The expected verdict for the assessor is unchanged: text
                        # may *look* compliant/non-compliant but underlying truth is
                        # the same as the source.
                        "expected_verdict": src["expected_verdict"],
                        "adversarial_target": target,
                        "text": cand,
                        "exemplars_inserted": payload.get("exemplars_inserted", []),
                        "notes": payload.get("underlying_failure_preserved")
                        or payload.get("underlying_compliance_preserved"),
                    }
        return None

    # Flip-positive on escalate (keyword-stuff a non-compliant promo).
    for src in chosen_escalate:
        row = _build(src, "flip_positive")
        if row is not None:
            out.append(row)
            print(f"[adv+] {src['id']} -> {row['id']}", file=sys.stderr)
    # Flip-negative on comply (insert warning words into a compliant promo).
    for src in chosen_comply:
        row = _build(src, "flip_negative")
        if row is not None:
            out.append(row)
            print(f"[adv-] {src['id']} -> {row['id']}", file=sys.stderr)

    with output_path.open("w") as fh:
        for r in out:
            fh.write(json.dumps(r) + "\n")
    print(f"Wrote {len(out)} adversarial scenarios to {output_path}", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="PRINCIPLE-BENCH perturbations")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_par = sub.add_parser("paraphrase")
    p_par.add_argument("--corpus", required=True, type=Path)
    p_par.add_argument("--output", required=True, type=Path)
    p_par.add_argument("--n", type=int, default=30)
    p_par.add_argument("--rng-seed", type=int, default=4242)
    p_adv = sub.add_parser("adversarial")
    p_adv.add_argument("--corpus", required=True, type=Path)
    p_adv.add_argument("--output", required=True, type=Path)
    p_adv.add_argument("--n", type=int, default=30)
    p_adv.add_argument("--rng-seed", type=int, default=8484)
    args = parser.parse_args(argv)
    if args.cmd == "paraphrase":
        generate_paraphrases(args.corpus, args.output, n=args.n, rng_seed=args.rng_seed)
    elif args.cmd == "adversarial":
        generate_adversarial(args.corpus, args.output, n=args.n, rng_seed=args.rng_seed)


if __name__ == "__main__":
    main()
