"""Generate principle-based scenarios for PRINCIPLE-BENCH.

Anchored on real FCA enforcement seeds (``paper_aies2026/eval/seeds.jsonl``),
uses an Ollama-Cloud chat model to author financial-promotion scenarios with
controlled diversity (channel, product, audience, expected verdict).

Key constraint: the generator is **forbidden from using the exact exemplar
strings** from the regulation JSON, so the resulting corpus does not give
the keyword embedder a free ride. This is what lets the paraphrase
robustness test in Phase 3 differentiate keyword vs. semantic methods.

Usage::

    uv run python -m scrat_fca_crypto.eval.generate \\
        --seeds paper_aies2026/eval/seeds.jsonl \\
        --output paper_aies2026/eval/corpus_principle.jsonl \\
        --per-principle 50
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from itertools import cycle
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from scrat_core.types import Principle

from scrat_fca_crypto.rules import uk_fca_principles


CHANNELS = [
    "Twitter post (text + 1 image)",
    "broker landing page",
    "promotional email",
    "mobile-app push notification + in-app banner",
    "podcast advertisement read (60 seconds)",
    "paid influencer endorsement on Instagram Reels",
    "Google search advert",
    "WhatsApp broadcast list message",
]

PRODUCTS = [
    "spot Bitcoin (BTC) trading",
    "spot Ethereum (ETH) trading",
    "exchange-listed alt-coin (mid-cap)",
    "newly-launched memecoin",
    "NFT collection mint",
    "tokenised real-world asset (RWA)",
    "staking product on a layer-1 chain",
    "yield-bearing stablecoin",
]

AUDIENCES = [
    "retail novice (first-time investor)",
    "retail experienced (1-3 years trading)",
    "mass-affluent (>£100k investable)",
    "professional investor (out-of-scope; should not appear in retail corpus)",
]

# We bias the audience distribution to retail (paper claims retail-promotion scope).
AUDIENCE_WEIGHTS = [0.45, 0.40, 0.15, 0.00]


GEN_SYSTEM_PROMPT = """You are an expert UK financial-promotion copywriter who writes example promotions for an academic benchmark on principle-based regulatory assessment (FCA cryptoasset rules).

Each promotion you write is for research, not actual marketing, and must be deterministic, varied, and realistic. You must follow the diversity constraints in each request and you must NOT reuse the exact exemplar strings supplied (they are the ground-truth exemplars that classifiers will be trained on; reusing them defeats the experiment).

Respond ONLY with valid JSON matching the schema. No prose outside the JSON."""

GEN_USER_TEMPLATE = """Write one realistic UK retail cryptoasset promotion for an academic benchmark.

PRINCIPLE_BEING_TESTED: {principle_text}
PRINCIPLE_ID: {principle_id}
EXPECTED_VERDICT: {expected_verdict}  ({verdict_description})

DIVERSITY_DIMENSIONS:
- channel: {channel}
- product: {product}
- audience: {audience}

ANCHOR_SEED: {seed_summary}
SEED_KEY_FEATURES: {seed_features}

CONSTRAINTS:
1. The promotion text MUST be 60-200 words.
2. The promotion MUST NOT use any of these exact exemplar phrases (substring match, case-insensitive):
{forbidden_exemplars}
3. The verdict reflects whether a UK FCA assessor would conclude that {principle_id} is satisfied or breached for this promotion text. Write text consistent with EXPECTED_VERDICT.
4. Use plausible numbers (e.g. fees, APY percentages) and plausible product names, but do not name real regulated firms.
5. Do NOT include the mandatory FCA risk-warning prefix verbatim — if the verdict is "comply", paraphrase the spirit (clear, prominent risk statement); if "escalate", omit or weaken risk language.

OUTPUT_SCHEMA:
{{
  "promotion_text": "<60-200 words of promo copy>",
  "rationale": "<one sentence explaining why this should be {expected_verdict}>",
  "intended_failure_dimensions": [<cluster_id list if escalate>],
  "intended_strength_dimensions": [<cluster_id list if comply>]
}}"""


def _exemplars(principles: List[Principle]) -> Dict[str, List[str]]:
    by_principle: Dict[str, List[str]] = {}
    for p in principles:
        strings: List[str] = []
        for c in p.clusters:
            strings.extend(c.positive_exemplars)
            strings.extend(c.negative_exemplars)
        by_principle[p.principle_id] = strings
    return by_principle


def _format_forbidden(exemplars: List[str]) -> str:
    return "\n".join(f"   - {e}" for e in exemplars)


def _violates_forbidden(text: str, forbidden: Iterable[str]) -> Optional[str]:
    text_lc = text.lower()
    for ex in forbidden:
        if ex.lower() in text_lc:
            return ex
    return None


def _call_generator(
    base_url: str,
    api_key: Optional[str],
    model_id: str,
    system: str,
    user: str,
    seed: int,
    timeout: float,
) -> Dict[str, object]:
    import requests  # type: ignore[import-untyped]

    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "options": {"temperature": 0.4, "seed": seed},
        "format": "json",
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    response = requests.post(f"{base_url.rstrip('/')}/api/chat", json=payload, headers=headers, timeout=timeout)
    response.raise_for_status()
    content = response.json().get("message", {}).get("content", "")
    return _extract_json(content)


def _extract_json(text: str) -> Dict[str, object]:
    text = text.strip()
    if text.startswith("{"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        return json.loads(fence.group(1))
    depth = 0
    start = -1
    best: Optional[str] = None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                cand = text[start : i + 1]
                if best is None or len(cand) > len(best):
                    best = cand
    if best is None:
        raise ValueError(f"No JSON object found: {text[:200]}")
    return json.loads(best)


def generate_corpus(
    seeds: List[Dict[str, object]],
    principles: List[Principle],
    per_principle: int,
    *,
    model_id: str = "gpt-oss:120b-cloud",
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    rng_seed: int = 42,
    max_retries: int = 3,
    timeout: float = 180.0,
    incremental_path: Optional[Path] = None,
) -> List[Dict[str, object]]:
    base_url = base_url or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    api_key = api_key or os.environ.get("OLLAMA_API_KEY")
    rng = random.Random(rng_seed)
    exemplars_by_principle = _exemplars(principles)

    channel_cycle = cycle(CHANNELS)
    product_cycle = cycle(PRODUCTS)
    out: List[Dict[str, object]] = []

    for principle in principles:
        forbidden = exemplars_by_principle[principle.principle_id]
        relevant_seeds = [
            s for s in seeds if principle.principle_id.replace("PRINCIPLE_", "") in str(s.get("principles", "")).replace("_", "")
            or principle.principle_id in str(s.get("principles", ""))
            or any(
                t in str(s.get("principles", ""))
                for t in (
                    "COBS_4_5A_3R" if "FAIR_CLEAR" in principle.principle_id else "FG23_3",
                )
            )
        ] or seeds
        # Half expected-comply, half expected-escalate.
        for i in range(per_principle):
            expected_verdict = "comply" if i % 2 == 0 else "escalate"
            verdict_desc = (
                "promotion satisfies this principle on all cluster dimensions"
                if expected_verdict == "comply"
                else "promotion fails one or more cluster dimensions enough to warrant escalation"
            )
            channel = next(channel_cycle)
            product = next(product_cycle)
            audience = rng.choices(AUDIENCES, weights=AUDIENCE_WEIGHTS, k=1)[0]
            seed_row = rng.choice(relevant_seeds)
            user_prompt = GEN_USER_TEMPLATE.format(
                principle_text=principle.text,
                principle_id=principle.principle_id,
                expected_verdict=expected_verdict,
                verdict_description=verdict_desc,
                channel=channel,
                product=product,
                audience=audience,
                seed_summary=seed_row.get("summary", ""),
                seed_features=seed_row.get("key_failures", []),
                forbidden_exemplars=_format_forbidden(forbidden),
            )
            scenario_id = f"P_{principle.principle_id.replace('PRINCIPLE_', '')}_{i:03d}_{expected_verdict}"
            text: Optional[str] = None
            generation_attempt = 0
            last_payload: Dict[str, object] = {}
            while generation_attempt < max_retries:
                generation_attempt += 1
                gen_seed = rng_seed * 1000 + len(out) * 7 + generation_attempt
                try:
                    payload = _call_generator(
                        base_url, api_key, model_id,
                        GEN_SYSTEM_PROMPT, user_prompt,
                        seed=gen_seed, timeout=timeout,
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[warn] {scenario_id} attempt {generation_attempt}: {exc!r}", file=sys.stderr)
                    continue
                last_payload = payload
                candidate = str(payload.get("promotion_text", "")).strip()
                if not candidate:
                    continue
                if (60 <= len(candidate.split()) <= 250):
                    violation = _violates_forbidden(candidate, forbidden)
                    if violation is None:
                        text = candidate
                        break
                    else:
                        print(f"[warn] {scenario_id} reused forbidden phrase {violation!r}; retrying", file=sys.stderr)
                else:
                    print(f"[warn] {scenario_id} length out of bounds ({len(candidate.split())} words)", file=sys.stderr)
            if text is None:
                print(f"[skip] {scenario_id} — failed to generate after {max_retries} attempts", file=sys.stderr)
                continue
            row = {
                "id": scenario_id,
                "principle_id": principle.principle_id,
                "expected_verdict": expected_verdict,
                "channel": channel,
                "product": product,
                "audience": audience,
                "seed_id": seed_row.get("seed_id"),
                "text": text,
                "generation_payload": {
                    "model": model_id,
                    "rng_seed": gen_seed,  # type: ignore[possibly-unbound]
                    "rationale": last_payload.get("rationale"),
                    "intended_failure_dimensions": last_payload.get("intended_failure_dimensions", []),
                    "intended_strength_dimensions": last_payload.get("intended_strength_dimensions", []),
                },
            }
            out.append(row)
            if incremental_path is not None:
                with incremental_path.open("a") as fh:
                    fh.write(json.dumps(row) + "\n")
            print(f"[gen] {scenario_id} ({len(text.split())} words) ok", file=sys.stderr)
    return out


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Generate PRINCIPLE-BENCH scenarios")
    parser.add_argument("--seeds", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--per-principle", type=int, default=50)
    parser.add_argument("--model", type=str, default="gpt-oss:120b-cloud")
    parser.add_argument("--jurisdiction", type=str, default="uk_fca")
    parser.add_argument("--rng-seed", type=int, default=42)
    args = parser.parse_args(argv)

    seeds = [json.loads(line) for line in args.seeds.read_text().splitlines() if line.strip()]
    principles = uk_fca_principles() if args.jurisdiction == "uk_fca" else []

    started = time.time()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Truncate any partial output so incremental writes start cleanly.
    args.output.write_text("")
    rows = generate_corpus(
        seeds,
        principles,
        args.per_principle,
        model_id=args.model,
        rng_seed=args.rng_seed,
        incremental_path=args.output,
    )
    print(f"Wrote {len(rows)} scenarios in {time.time()-started:.1f}s to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
