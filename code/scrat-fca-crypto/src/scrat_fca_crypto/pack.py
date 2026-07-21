"""Rule-pack factory for the ``scrat.rule_packs`` entry-point group.

The SCRAT CLI / server discover this pack via ``scrat_core.discover_rule_packs()``
and call ``rule_pack()`` to get its metadata + machinery.
"""

from __future__ import annotations

from typing import Any, Dict, List

from scrat_core.jurisdiction import JurisdictionProfile
from scrat_core.types import JurisdictionType

from scrat_fca_crypto.regulations import load_all
from scrat_fca_crypto.scenarios import all_scenarios
from scrat_fca_crypto.verifier import MultiJurisdictionVerifier
from scrat_fca_crypto.provenance import rule_pack_digests


def rule_pack() -> Dict[str, Any]:
    """Return the FCA crypto-promotions rule pack as a dict.

    Shape (consumed by ``scrat-cli`` and ``scrat-server``)::

        {
            "id": "fca/crypto-promotions",
            "version": "0.3.0",
            "title": "...",
            "jurisdictions": ["uk_fca", "eu_mica", "us_sec"],
            "regulations": [...],         # all 31 rules across regimes,
                                          # each tagged with "jurisdiction"
            "rules_count": 31,
            "verifier": MultiJurisdictionVerifier,    # class, not instance
            "scenarios": all_scenarios,               # callable returning Scenario list
            "digests": {"uk_fca": "...", "eu_mica": "...", "us_sec": "..."},
        }
    """
    packs = load_all()
    regulations: List[Dict[str, Any]] = []
    for jurisdiction, pack in packs.items():
        for rule in pack["rules"]:
            regulations.append({**rule, "jurisdiction": jurisdiction})

    return {
        "id": "fca/crypto-promotions",
        "version": "0.3.0",
        "title": (
            "FCA cryptoasset financial-promotion regime "
            "(UK FCA + EU MiCA + US SEC)"
        ),
        "jurisdictions": list(packs.keys()),
        "regulations": regulations,
        "rules_count": len(regulations),
        "verifier": MultiJurisdictionVerifier,
        "scenarios": all_scenarios,
        "digests": rule_pack_digests(),
        "jurisdiction_profiles": {
            "uk_fca": JurisdictionProfile(
                jurisdiction_id="uk_fca",
                jurisdiction_type=JurisdictionType.OUTCOME_BASED,
                description="UK FCA outcome-based regime (rules + principles)",
            ),
            "eu_mica": JurisdictionProfile(
                jurisdiction_id="eu_mica",
                jurisdiction_type=JurisdictionType.RULE_BASED,
                description="EU MiCA rule-based regime",
            ),
            "us_sec": JurisdictionProfile(
                jurisdiction_id="us_sec",
                jurisdiction_type=JurisdictionType.RULE_BASED,
                description="US SEC rule-based regime",
            ),
        },
    }


__all__ = ["rule_pack"]
