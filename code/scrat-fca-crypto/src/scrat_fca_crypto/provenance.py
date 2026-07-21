"""Rule-pack content hashing + replayable proof artifacts.

Production deployments need to answer two questions a year after the fact:

1. **Which rule pack was in force when this verdict was emitted?**
   Solved by content-hashing every jurisdiction's (regulations + encoded
   clauses) into a stable digest and embedding the digest in every proof.

2. **Can we reproduce the verdict from the original inputs?**
   Solved by serialising the inputs (promotion, client, investment) and
   verdict to JSON, then re-executing the same evaluation and asserting
   the new verdict matches.

Both properties matter to FCA / ESMA / SEC supervisors who can demand a
proof artifact months after the event.

This module delegates the domain-agnostic primitives
(hashing, JSON serialisation, proof-record assembly, persistence) to
:mod:`scrat_core.provenance` and only owns the FCA-pack-specific shape:
the per-jurisdiction digest map and the
``Promotion``/``Client``/``Investment`` reconstruction path used by
:func:`replay`.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple

from scrat_core.provenance import (
    content_hash_rule_pack,
    make_proof_record as _core_make_proof_record,
    new_proof_id,
    read_proof,
    to_jsonable,
    write_proof,
)

from scrat_fca_crypto import __version__ as _PACK_VERSION
from scrat_fca_crypto.model import (
    Categorisation,
    Client,
    CoolingOff,
    FCAClientCategory,
    Investment,
    PersonalisedWarning,
    Promotion,
    SECClientCategory,
)
from scrat_fca_crypto.regulations import load_all
from scrat_fca_crypto.rules import rules_for
from scrat_fca_crypto.verifier import AggregatedVerdict


_JURISDICTIONS = ("uk_fca", "eu_mica", "us_sec")


# ---------------------------------------------------------------------------
# Rule-pack hashing
# ---------------------------------------------------------------------------

def _hash_jurisdiction_pack(jurisdiction: str) -> str:
    """Stable digest of (regulation corpus + encoded rule clauses).

    Two pieces matter: the regulation IDs/texts (data) and the way each one
    has been encoded as Horn clauses (code). Either changing should change
    the hash, so a verdict pinned to a hash can be re-validated against the
    same code-and-data pair months later.

    Implemented on top of :func:`scrat_core.provenance.content_hash_rule_pack`
    so every domain pack hashes its inputs the same way.
    """
    pack = load_all()[jurisdiction]
    # ``content_hash_rule_pack`` accepts a sequence of regulation dicts. The
    # JSON pack is itself a dict; wrapping it preserves its full structure
    # (rule list + metadata) inside the digest, byte-stable across runs.
    return content_hash_rule_pack(
        regulations=[pack],
        rules=rules_for(jurisdiction),
    )


def rule_pack_digests() -> Dict[str, str]:
    """Deterministic digest per jurisdiction. Stable across runs."""
    return {j: _hash_jurisdiction_pack(j) for j in _JURISDICTIONS}


# ---------------------------------------------------------------------------
# Proof record assembly
# ---------------------------------------------------------------------------

def make_proof_record(
    verdict: AggregatedVerdict,
    promotion: Promotion,
    client: Client,
    investment: Investment,
) -> Dict[str, Any]:
    """Produce a self-contained, JSON-serialisable proof record.

    The record captures:
      - input fingerprint (promotion, client, investment)
      - rule-pack digests for each applicable jurisdiction
      - per-jurisdiction verdict (violations + citations + derivation steps)
      - a fresh proof_id

    Two records produced from identical inputs against identical rule packs
    will differ only in proof_id and timestamp; everything else is byte-stable.
    """
    digests = rule_pack_digests()

    per_jurisdiction_records: Dict[str, Any] = {}
    for jurisdiction, jv in verdict.per_jurisdiction.items():
        per_jurisdiction_records[jurisdiction] = {
            "compliant": jv.compliant,
            "rules_evaluated": jv.rules_evaluated,
            "rule_pack_digest": digests[jurisdiction],
            "violations": jv.violations,
            "regulations_cited": jv.regulations_cited,
            "derivation_steps": jv.proof.derivation_steps,
            "facts_count": len(jv.proof.facts),
            "derived_facts_count": len(jv.proof.derived_facts),
        }

    # Use the kernel helper to mint the id so every SCRAT proof shares the
    # same identifier shape.
    return {
        "proof_id": new_proof_id(),
        "scrat_version": _PACK_VERSION,
        "evaluated_at": to_jsonable(verdict.evaluated_at),
        "promotion": to_jsonable(promotion),
        "client": to_jsonable(client),
        "investment": to_jsonable(investment),
        "applicable_jurisdictions": list(verdict.applicable_jurisdictions),
        "compliant": verdict.compliant,
        "total_violations": verdict.total_violations,
        "all_regulations_cited": verdict.all_regulations_cited,
        "per_jurisdiction": per_jurisdiction_records,
    }


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------

def reconstruct_inputs(record: Dict[str, Any]) -> Tuple[Promotion, Client, Investment]:
    """Rebuild the (Promotion, Client, Investment) from a serialised proof.

    Replays must be byte-identical for the verdict to match — which is why
    the model imports here are exactly the same types used at write time.
    Any model-shape change requires a rule-pack version bump and an explicit
    upgrade path; this function is intentionally strict to surface drift.
    """
    # Local import keeps the module graph tight in the rare case a downstream
    # caller re-uses ``provenance`` without ``model``.
    from scrat_fca_crypto.model import Channel, ProductType

    p = record["promotion"]
    promotion = Promotion(
        id=p["id"],
        channel=Channel(p["channel"]),
        product_types=[ProductType(t) for t in p["product_types"]],
        headline_warning_present=p["headline_warning_present"],
        warning_text_compliant=p["warning_text_compliant"],
        incentive_offered=p["incentive_offered"],
        incentive_contingent_on_investment=p["incentive_contingent_on_investment"],
        fee_disclosure_present=p["fee_disclosure_present"],
        fair_clear_balanced=p["fair_clear_balanced"],
        targets_uk=p["targets_uk"],
        targets_eu=p["targets_eu"],
        origin_us=p["origin_us"],
        white_paper_published=p["white_paper_published"],
        white_paper_referenced=p["white_paper_referenced"],
        nca_notification_made=p["nca_notification_made"],
        art_risk_warning_present=p["art_risk_warning_present"],
        identifiable_as_marketing=p["identifiable_as_marketing"],
        paid_promotion=p["paid_promotion"],
        compensation_disclosed=p["compensation_disclosed"],
        general_solicitation=p["general_solicitation"],
        performance_advertised=p["performance_advertised"],
        performance_disclosures_compliant=p["performance_disclosures_compliant"],
        registration_filed=p["registration_filed"],
        exemption_applies=p["exemption_applies"],
        recommendation_made=p["recommendation_made"],
        communicator_authorised_uk=p["communicator_authorised_uk"],
        communicator_authorised_eu=p["communicator_authorised_eu"],
        broker_dealer_us=p["broker_dealer_us"],
        investment_adviser_us=p["investment_adviser_us"],
        smf16_assigned=p["smf16_assigned"],
        promotion_approver_traceable=p["promotion_approver_traceable"],
        compliance_record_retained=p["compliance_record_retained"],
    )

    c = record["client"]
    cat = c["categorisation"]
    started_at = (
        datetime.fromisoformat(cat["started_at"]) if cat.get("started_at") else None
    )
    pw = c["personalised_warning"]
    cool = c["cooling_off"]
    cool_started = (
        datetime.fromisoformat(cool["started_at"]) if cool.get("started_at") else None
    )

    client = Client(
        id=c["id"],
        is_retail=c["is_retail"],
        knowledge_score=c["knowledge_score"],
        uk_resident=c["uk_resident"],
        eu_resident=c["eu_resident"],
        us_person=c["us_person"],
        categorisation=Categorisation(
            category=FCAClientCategory(cat["category"]),
            started_at=started_at,
            sec_category=SECClientCategory(cat["sec_category"]),
            accredited_verification_documented=cat["accredited_verification_documented"],
        ),
        first_time_investor=c["first_time_investor"],
        investment_share_of_net_assets=c["investment_share_of_net_assets"],
        total_loss_capacity=c["total_loss_capacity"],
        suitability_assessed=c["suitability_assessed"],
        suitability_passed=c["suitability_passed"],
        pre_contractual_information_provided=c["pre_contractual_information_provided"],
        form_crs_delivered=c["form_crs_delivered"],
        personalised_warning=PersonalisedWarning(
            shown=pw["shown"],
            acknowledged=pw["acknowledged"],
            shown_at=datetime.fromisoformat(pw["shown_at"]) if pw.get("shown_at") else None,
        ),
        cooling_off=CoolingOff(started_at=cool_started),
    )
    # appropriateness is reconstructed from raw dict
    a = c["appropriateness"]
    client.appropriateness.assessed = a["assessed"]
    client.appropriateness.passed = a["passed"]
    client.appropriateness.knowledge_score = a["knowledge_score"]

    inv_dict = record["investment"]
    investment = Investment(
        promotion_id=inv_dict["promotion_id"],
        client_id=inv_dict["client_id"],
        attempted_at=datetime.fromisoformat(inv_dict["attempted_at"]),
    )

    return promotion, client, investment


def replay(record: Dict[str, Any]) -> Dict[str, Any]:
    """Re-execute the verdict from a stored proof and report drift.

    Returns a dict with ``digests_match`` (rule pack hashes still match the
    record), ``verdict_matches`` (recomputed verdict equals the stored one),
    and per-jurisdiction comparison details.
    """
    # Local import to avoid a module-graph cycle at import time.
    from scrat_fca_crypto.verifier import MultiJurisdictionVerifier

    promotion, client, investment = reconstruct_inputs(record)
    current_digests = rule_pack_digests()

    digests_match = all(
        current_digests[j] == record["per_jurisdiction"][j]["rule_pack_digest"]
        for j in record["applicable_jurisdictions"]
    )

    verdict = MultiJurisdictionVerifier().verify(promotion, client, investment)

    per_jurisdiction_match: Dict[str, bool] = {}
    for j, expected in record["per_jurisdiction"].items():
        actual = verdict.per_jurisdiction.get(j)
        if actual is None:
            per_jurisdiction_match[j] = False
            continue
        per_jurisdiction_match[j] = (
            actual.compliant == expected["compliant"]
            and {v["predicate"] for v in actual.violations}
            == {v["predicate"] for v in expected["violations"]}
        )

    return {
        "digests_match": digests_match,
        "verdict_matches": verdict.compliant == record["compliant"],
        "per_jurisdiction_match": per_jurisdiction_match,
        "recomputed_compliant": verdict.compliant,
        "recomputed_total_violations": verdict.total_violations,
    }


# Re-export the kernel persistence helpers so callers don't need to import
# ``scrat_core.provenance`` separately when they're already working with
# this pack's records.
def write_record(record: Dict[str, Any], directory: Path | str) -> Path:
    """Persist a proof record as ``<proof_id>.json``."""
    return write_proof(record, directory)


def read_record(path: Path | str) -> Dict[str, Any]:
    """Read a proof record from disk."""
    return read_proof(path)


__all__ = [
    "rule_pack_digests",
    "make_proof_record",
    "reconstruct_inputs",
    "replay",
    "write_record",
    "read_record",
    # Convenience re-exports of the kernel helpers
    "to_jsonable",
    "new_proof_id",
    "write_proof",
    "read_proof",
]
