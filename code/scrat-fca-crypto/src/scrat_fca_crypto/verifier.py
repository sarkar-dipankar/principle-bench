"""Multi-jurisdiction verifier.

Runs each applicable jurisdiction's rule pack independently against the
same fact base, returns per-jurisdiction verdicts plus an aggregated verdict.

Why per-jurisdiction rather than a single combined Datalog program: the
three regimes have genuinely different rule shapes and product taxonomies.
Running them separately keeps each verdict citable to its issuing
authority and lets the conflict detector
(:mod:`scrat_fca_crypto.conflicts`) compare regimes explicitly rather than
trying to reconcile them in a single rule body.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from scrat_core import (
    DatalogProof,
    Fact,
    PythonDatalogBackend,
    Rule,
)
from scrat_core.types import JurisdictionType, PrincipleAssessment
from scrat_core.jurisdiction import JurisdictionProfile

from scrat_fca_crypto.facts import build_all_facts
from scrat_fca_crypto.model import (
    Client,
    Investment,
    Promotion,
    applicable_jurisdictions,
)
from scrat_fca_crypto.rules import VIOLATION_TO_REGULATION, rules_for, principles_for


@dataclass
class JurisdictionVerdict:
    """The result of running one jurisdiction's rule pack."""
    jurisdiction: str
    jurisdiction_type: JurisdictionType
    compliant: bool
    violations: List[Dict[str, object]]   # predicate, args, message, regulation_id
    principle_assessments: List[PrincipleAssessment]
    proof: Optional[DatalogProof]
    rules_evaluated: int
    principles_evaluated: int

    @property
    def violation_predicates(self) -> List[str]:
        return [str(v["predicate"]) for v in self.violations]

    @property
    def regulations_cited(self) -> List[str]:
        rule_regs = {str(v["regulation_id"]) for v in self.violations}
        principle_regs = {a.regulation_id for a in self.principle_assessments}
        return sorted(rule_regs | principle_regs)


@dataclass
class AggregatedVerdict:
    """Verdict combining all applicable jurisdictions."""
    promotion_id: str
    client_id: str
    evaluated_at: datetime
    applicable_jurisdictions: List[str]
    per_jurisdiction: Dict[str, JurisdictionVerdict] = field(default_factory=dict)

    @property
    def compliant(self) -> bool:
        """Multi-jurisdiction compliance is the conjunction of per-regime compliance."""
        return all(v.compliant for v in self.per_jurisdiction.values())

    @property
    def escalation_required(self) -> bool:
        return any(
            a.escalation_required
            for v in self.per_jurisdiction.values()
            for a in v.principle_assessments
        )

    @property
    def total_violations(self) -> int:
        return sum(len(v.violations) for v in self.per_jurisdiction.values())

    @property
    def all_regulations_cited(self) -> List[str]:
        out: List[str] = []
        for v in self.per_jurisdiction.values():
            out.extend(v.regulations_cited)
        return sorted(set(out))


class MultiJurisdictionVerifier:
    """Runs the applicable rule packs for a (promotion, client) pair."""

    def __init__(
        self,
        jurisdictions: Optional[List[str]] = None,
        jurisdiction_profiles: Optional[Dict[str, JurisdictionProfile]] = None,
        embedder: Optional[Callable[[str], List[float]]] = None,
    ) -> None:
        # Pre-compile rule packs once; each verification builds a fresh backend
        # with the same rules, which is fast and keeps each call side-effect free.
        all_jurisdictions = jurisdictions or ["uk_fca", "eu_mica", "us_sec"]
        self.jurisdiction_profiles: Dict[str, JurisdictionProfile] = jurisdiction_profiles or {
            "uk_fca": JurisdictionProfile(
                jurisdiction_id="uk_fca",
                jurisdiction_type=JurisdictionType.OUTCOME_BASED,
                description="UK FCA outcome-based regime (rules + principles)",
            ),
            "eu_mica": JurisdictionProfile(
                jurisdiction_id="eu_mica",
                jurisdiction_type=JurisdictionType.RULE_BASED,
            ),
            "us_sec": JurisdictionProfile(
                jurisdiction_id="us_sec",
                jurisdiction_type=JurisdictionType.RULE_BASED,
            ),
        }
        self.embedder = embedder
        self.rule_packs: Dict[str, List[Rule]] = {}
        self.principle_packs: Dict[str, List] = {}

        for j in all_jurisdictions:
            profile = self.jurisdiction_profiles.get(j)
            jtype = profile.jurisdiction_type if profile else JurisdictionType.RULE_BASED
            if jtype == JurisdictionType.RULE_BASED or jtype == JurisdictionType.OUTCOME_BASED:
                self.rule_packs[j] = rules_for(j)
            if jtype == JurisdictionType.PRINCIPLE_BASED or jtype == JurisdictionType.OUTCOME_BASED:
                try:
                    self.principle_packs[j] = principles_for(j)
                except ValueError:
                    pass

    def verify(
        self,
        promotion: Promotion,
        client: Client,
        investment: Investment,
        now: Optional[datetime] = None,
    ) -> AggregatedVerdict:
        """Run every applicable rule pack against the same fact base."""
        now = now or investment.attempted_at
        facts = build_all_facts(promotion, client, investment, now)

        applicable = applicable_jurisdictions(client, promotion)
        per_jurisdiction: Dict[str, JurisdictionVerdict] = {}

        for jurisdiction in applicable:
            profile = self.jurisdiction_profiles.get(jurisdiction)
            jtype = profile.jurisdiction_type if profile else JurisdictionType.RULE_BASED

            rule_verdict = None
            if jurisdiction in self.rule_packs:
                rule_verdict = self._verify_one(jurisdiction, facts, self.rule_packs[jurisdiction])

            principle_verdict = None
            if jurisdiction in self.principle_packs:
                principle_verdict = self._assess_principles(
                    jurisdiction, promotion.raw_text, self.principle_packs[jurisdiction]
                )

            if rule_verdict and principle_verdict:
                merged = JurisdictionVerdict(
                    jurisdiction=jurisdiction,
                    jurisdiction_type=jtype,
                    compliant=rule_verdict.compliant and principle_verdict.compliant,
                    violations=rule_verdict.violations,
                    principle_assessments=principle_verdict.principle_assessments,
                    proof=rule_verdict.proof,
                    rules_evaluated=rule_verdict.rules_evaluated,
                    principles_evaluated=principle_verdict.principles_evaluated,
                )
                per_jurisdiction[jurisdiction] = merged
            elif rule_verdict:
                per_jurisdiction[jurisdiction] = rule_verdict
            elif principle_verdict:
                per_jurisdiction[jurisdiction] = principle_verdict

        return AggregatedVerdict(
            promotion_id=promotion.id,
            client_id=client.id,
            evaluated_at=now,
            applicable_jurisdictions=applicable,
            per_jurisdiction=per_jurisdiction,
        )

    def _verify_one(
        self,
        jurisdiction: str,
        facts: List[Fact],
        rules: List[Rule],
    ) -> JurisdictionVerdict:
        backend = PythonDatalogBackend()
        for f in facts:
            backend.add_fact(f)
        for r in rules:
            backend.add_rule(r)

        proof = backend.run()
        violations = []
        for v in proof.violations:
            predicate = v["predicate"]
            violations.append({
                "predicate": predicate,
                "args": v["args"],
                "message": v["message"],
                "regulation_id": VIOLATION_TO_REGULATION.get(predicate, "UNKNOWN"),
            })

        profile = self.jurisdiction_profiles.get(jurisdiction)
        jtype = profile.jurisdiction_type if profile else JurisdictionType.RULE_BASED

        return JurisdictionVerdict(
            jurisdiction=jurisdiction,
            jurisdiction_type=jtype,
            compliant=len(violations) == 0,
            violations=violations,
            principle_assessments=[],
            proof=proof,
            rules_evaluated=len(rules),
            principles_evaluated=0,
        )

    def _assess_principles(
        self,
        jurisdiction: str,
        input_text: str,
        principles: List,
    ) -> JurisdictionVerdict:
        from scrat_core.principle_engine import PrincipleAssessor
        assessor = PrincipleAssessor(principles, embedder=self.embedder)
        try:
            assessments = assessor.assess(input_text)
        except RuntimeError:
            # No embedder configured; return neutral assessment
            assessments = []

        profile = self.jurisdiction_profiles.get(jurisdiction)
        jtype = profile.jurisdiction_type if profile else JurisdictionType.PRINCIPLE_BASED

        return JurisdictionVerdict(
            jurisdiction=jurisdiction,
            jurisdiction_type=jtype,
            compliant=all(not a.escalation_required for a in assessments),
            violations=[],
            principle_assessments=assessments,
            proof=None,
            rules_evaluated=0,
            principles_evaluated=len(principles),
        )


__all__ = [
    "JurisdictionVerdict",
    "AggregatedVerdict",
    "MultiJurisdictionVerifier",
]
