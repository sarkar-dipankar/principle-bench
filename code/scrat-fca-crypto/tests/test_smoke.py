"""Smoke-test imports."""

from __future__ import annotations

import scrat_fca_crypto


def test_top_level_import():
    assert scrat_fca_crypto.__version__ == "0.3.0"


def test_public_surface_complete():
    expected = {
        "Channel", "ProductType", "FCAClientCategory", "SECClientCategory",
        "Promotion", "Client", "Investment", "Categorisation", "CoolingOff",
        "Appropriateness", "PersonalisedWarning", "applicable_jurisdictions", "utc",
        "MultiJurisdictionVerifier", "AggregatedVerdict", "JurisdictionVerdict",
        "detect", "summarise_resolution", "Conflict", "ConflictKind",
        "rule_pack_digests", "make_proof_record", "replay",
        "all_scenarios", "Scenario", "rule_pack", "__version__",
    }
    actual = set(scrat_fca_crypto.__all__)
    assert expected.issubset(actual), f"missing: {expected - actual}"


def test_submodules_import():
    import scrat_fca_crypto.model
    import scrat_fca_crypto.facts
    import scrat_fca_crypto.rules
    import scrat_fca_crypto.verifier
    import scrat_fca_crypto.conflicts
    import scrat_fca_crypto.provenance
    import scrat_fca_crypto.scenarios
    import scrat_fca_crypto.pack
    import scrat_fca_crypto.regulations
