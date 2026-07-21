"""FCA cryptoasset financial-promotion compliance pack for SCRAT.

Multi-jurisdiction (UK FCA + EU MiCA + US SEC) Datalog rule encodings,
domain types, and 18 named scenarios. Discovered automatically by the
SCRAT CLI / server via the ``scrat.rule_packs`` and
``scrat.scenario_suites`` entry-point groups.
"""

from __future__ import annotations

__version__ = "0.3.0"

from scrat_fca_crypto.model import (
    Channel,
    ProductType,
    FCAClientCategory,
    SECClientCategory,
    Promotion,
    Client,
    Investment,
    Categorisation,
    CoolingOff,
    Appropriateness,
    PersonalisedWarning,
    applicable_jurisdictions,
    utc,
)
from scrat_fca_crypto.verifier import (
    MultiJurisdictionVerifier,
    AggregatedVerdict,
    JurisdictionVerdict,
)
from scrat_fca_crypto.conflicts import (
    detect,
    summarise_resolution,
    Conflict,
    ConflictKind,
)
from scrat_fca_crypto.provenance import (
    rule_pack_digests,
    make_proof_record,
    replay,
)
from scrat_fca_crypto.scenarios import all_scenarios, Scenario
from scrat_fca_crypto.pack import rule_pack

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
