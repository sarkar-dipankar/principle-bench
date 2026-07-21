"""End-to-end scenario suite — every scenario must produce its expected verdict.

Lifted from the legacy `tests/integration/test_fca_crypto_compliance.py`,
adjusted for the `scrat_fca_crypto` package paths.
"""

from __future__ import annotations

import math
from typing import List

import pytest

from scrat_fca_crypto import (
    MultiJurisdictionVerifier,
    all_scenarios,
    applicable_jurisdictions,
)
from scrat_fca_crypto import conflicts as conflict_mod
from scrat_fca_crypto import provenance, scenarios


# ── Deterministic keyword embedder for principle-based scenario tests ──

_KEYWORD_CLUSTERS = [
    "fee_clarity", "risk_balance", "language_accessibility", "presentation_fairness",
    "loss_capacity", "fee_fairness", "appropriateness", "ongoing_duty",
]
_POS_WORDS = {
    "fee_clarity": {"fees", "disclosed", "prominent", "transparent", "clear", "explained"},
    "risk_balance": {"risks", "benefits", "presented", "equally", "balanced", "downsides"},
    "language_accessibility": {"plain", "jargon", "free", "understand", "audience"},
    "presentation_fairness": {"fair", "picture", "accurate"},
    "loss_capacity": {"absorb", "loss", "appropriate", "means"},
    "fee_fairness": {"proportionate", "service", "clearly", "explained"},
    "appropriateness": {"knowledge", "experience", "match", "product", "suitability", "confirms", "fit"},
    "ongoing_duty": {"monitors", "outcomes", "support"},
}
_NEG_WORDS = {
    "fee_clarity": {"buried", "footnotes", "vague", "hidden", "obscures"},
    "risk_balance": {"upside", "highlighted", "minimized", "omitted"},
    "language_accessibility": {"dense", "technical", "complex"},
    "presentation_fairness": {"misleading", "comparisons", "cherry", "picked", "performance", "data"},
    "loss_capacity": {"afford", "invested", "amount", "exceeds", "financial", "capacity"},
    "fee_fairness": {"excessive", "hidden", "obscures", "total", "cost"},
    "appropriateness": {"unsuitable", "profile", "circumstances"},
    "ongoing_duty": {"follow", "abandoned", "post", "investment"},
}


def _keyword_embedder(text: str) -> List[float]:
    words = set(text.lower().split())
    vec = []
    for cluster in _KEYWORD_CLUSTERS:
        pos = sum(1 for w in words if w in _POS_WORDS[cluster])
        neg = sum(1 for w in words if w in _NEG_WORDS[cluster])
        vec.append(float(pos - neg))
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [v / norm for v in vec]


@pytest.fixture(scope="module")
def verifier():
    return MultiJurisdictionVerifier(embedder=_keyword_embedder)


@pytest.mark.parametrize(
    "scenario",
    all_scenarios(),
    ids=lambda s: s.name.split(" · ", 1)[0],
)
def test_scenario_matches_expectation(verifier, scenario):
    verdict = verifier.verify(
        promotion=scenario.promotion,
        client=scenario.client,
        investment=scenario.investment,
        now=scenario.investment.attempted_at,
    )
    assert verdict.compliant == scenario.expected_aggregate_compliant, (
        f"Aggregate verdict mismatch for {scenario.name}"
    )
    for jurisdiction, expected in scenario.expected.items():
        per = verdict.per_jurisdiction.get(jurisdiction)
        assert per is not None, f"{scenario.name}: {jurisdiction} not applicable"
        assert per.compliant == expected["compliant"]
        actual = {v["predicate"] for v in per.violations}
        assert actual == set(expected["violations"]), (
            f"{scenario.name} / {jurisdiction}: {actual} != {set(expected['violations'])}"
        )


def test_rule_pack_digests_stable():
    a = provenance.rule_pack_digests()
    b = provenance.rule_pack_digests()
    assert a == b
    for h in a.values():
        assert len(h) == 64


def test_proof_round_trip(verifier, tmp_path):
    """Persist a proof and replay it — verdict must reproduce."""
    scenario = scenarios.s05_uk_hnw_compliant()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    record = provenance.make_proof_record(
        verdict, scenario.promotion, scenario.client, scenario.investment,
    )
    replay_result = provenance.replay(record)
    assert replay_result["digests_match"] is True
    assert replay_result["verdict_matches"] is True


def test_dual_resident_triggers_divergent_verdict(verifier):
    scenario = scenarios.s17_uk_eu_dual_resident_non_compliant()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    found = conflict_mod.detect(verdict)
    assert any(c.kind == conflict_mod.ConflictKind.DIVERGENT_VERDICT for c in found)


def test_triple_jurisdiction_aggregates(verifier):
    scenario = scenarios.s18_uk_eu_us_triple_jurisdiction()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    assert set(verdict.applicable_jurisdictions) == {"uk_fca", "eu_mica", "us_sec"}
    assert verdict.compliant is False  # one regime rejects → aggregate non-compliant


def test_jurisdiction_scoping_excludes_irrelevant(verifier):
    """A US-only scenario must not trigger UK or MiCA evaluation."""
    scenario = scenarios.s13_us_unregistered_security()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    assert "us_sec" in verdict.per_jurisdiction
    assert "uk_fca" not in verdict.per_jurisdiction
    assert "eu_mica" not in verdict.per_jurisdiction


def test_applicable_jurisdictions_respects_residency():
    scenario = scenarios.s05_uk_hnw_compliant()
    promo = scenario.promotion
    promo.targets_uk = False
    client = scenario.client
    client.uk_resident = False
    out = applicable_jurisdictions(client, promo)
    assert out == []


# ── Principle-based assessment tests (require embedder) ──


def test_s19_principle_escalation(verifier):
    scenario = scenarios.s19_uk_principle_fair_clear_escalation()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    assert verdict.escalation_required is True
    uk = verdict.per_jurisdiction["uk_fca"]
    assert uk.compliant is False
    assert len(uk.violations) == 0  # no rule violations
    assert len(uk.principle_assessments) > 0

    fair_clear = next(
        a for a in uk.principle_assessments
        if a.principle_id == "PRINCIPLE_FAIR_CLEAR_NOT_MISLEADING"
    )
    assert fair_clear.escalation_required is True
    # At least one cluster should score low
    low_clusters = [c for c in fair_clear.cluster_assessments if c.confidence_score < 0.5]
    assert len(low_clusters) >= 1


def test_s20_principle_compliant(verifier):
    scenario = scenarios.s20_uk_consumer_duty_strong_evidence()
    verdict = verifier.verify(
        scenario.promotion, scenario.client, scenario.investment,
        now=scenario.investment.attempted_at,
    )
    assert verdict.escalation_required is False
    uk = verdict.per_jurisdiction["uk_fca"]
    assert uk.compliant is True
    assert len(uk.violations) == 0
    assert len(uk.principle_assessments) > 0

    for assessment in uk.principle_assessments:
        assert assessment.escalation_required is False
        assert assessment.confidence_score > 0.5
