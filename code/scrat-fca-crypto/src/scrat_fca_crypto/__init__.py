"""FCA cryptoasset financial-promotion compliance pack for SCRAT.

Multi-jurisdiction (UK FCA + EU MiCA + US SEC) Datalog rule encodings,
domain types, and 18 named scenarios. Discovered automatically by the
SCRAT CLI / server via the ``scrat.rule_packs`` and
``scrat.scenario_suites`` entry-point groups.
"""

from __future__ import annotations

from importlib import import_module

__version__ = "0.3.0"

# Public names are imported on first access: most of these modules need scrat-core,
# while the stdlib-only parts of ``eval`` do not.
_EXPORTS = {
    "model": ("Channel", "ProductType", "FCAClientCategory", "SECClientCategory", "Promotion", "Client", "Investment", "Categorisation", "CoolingOff", "Appropriateness", "PersonalisedWarning", "applicable_jurisdictions", "utc"),
    "verifier": ("MultiJurisdictionVerifier", "AggregatedVerdict", "JurisdictionVerdict"),
    "conflicts": ("detect", "summarise_resolution", "Conflict", "ConflictKind"),
    "provenance": ("rule_pack_digests", "make_proof_record", "replay"),
    "scenarios": ("all_scenarios", "Scenario"),
    "pack": ("rule_pack",),
}


def __getattr__(name):
    for module, names in _EXPORTS.items():
        if name in names:
            value = getattr(import_module(f"{__name__}.{module}"), name)
            globals()[name] = value
            return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "__version__",
    # model
    "Channel",
    "ProductType",
    "FCAClientCategory",
    "SECClientCategory",
    "Promotion",
    "Client",
    "Investment",
    "Categorisation",
    "CoolingOff",
    "Appropriateness",
    "PersonalisedWarning",
    "applicable_jurisdictions",
    "utc",
    # verifier
    "MultiJurisdictionVerifier",
    "AggregatedVerdict",
    "JurisdictionVerdict",
    # conflicts
    "detect",
    "summarise_resolution",
    "Conflict",
    "ConflictKind",
    # provenance
    "rule_pack_digests",
    "make_proof_record",
    "replay",
    # scenarios
    "all_scenarios",
    "Scenario",
    # pack registry
    "rule_pack",
]
