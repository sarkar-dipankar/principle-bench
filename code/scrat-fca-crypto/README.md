# scrat-fca-crypto

> The first SCRAT domain pack: a multi-jurisdiction cryptoasset financial-promotion compliance rule set covering **UK FCA** (PS23/6 + COBS), **EU MiCA** (Reg. 2023/1114), and **US SEC** (Securities Act + Reg BI + Reg D 506(c)).

`scrat-fca-crypto` is a self-contained domain pack that any SCRAT host (the
`scrat` CLI, the `scrat-server` HTTP service, or your own embedding) can
discover and use without modifying core. It plugs in via standard Python
entry points so installing the wheel is the only configuration step.

## Install

```bash
pip install scrat-fca-crypto
```

The pack only requires `scrat-core` plus `pydantic` and `structlog` — no
heavy ML dependencies. It deploys cleanly into containers and serverless
runtimes that need to run compliance checks without pulling in transformer
weights.

## Quick start

```python
from scrat_fca_crypto import (
    MultiJurisdictionVerifier,
    Promotion, Client, Investment,
    Channel, ProductType, FCAClientCategory, Categorisation,
    utc,
)

verifier = MultiJurisdictionVerifier()

promo = Promotion(
    id="P-DEMO", channel=Channel.EMAIL,
    product_types=[ProductType.RMMI_UK],
    headline_warning_present=True, warning_text_compliant=True,
    fair_clear_balanced=True, identifiable_as_marketing=True,
    targets_uk=True,
    communicator_authorised_uk=True,
    smf16_assigned=True, promotion_approver_traceable=True,
    compliance_record_retained=True,
)
client = Client(
    id="C-DEMO", uk_resident=True, is_retail=True, knowledge_score=5,
    categorisation=Categorisation(
        category=FCAClientCategory.CERTIFIED_HNW,
        started_at=utc(2026, 1, 1),
    ),
)
inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=utc(2026, 4, 29))

verdict = verifier.verify(promo, client, inv)
print(verdict.compliant, verdict.total_violations)
```

## Auto-discovery

The pack registers itself with the SCRAT toolkit through two entry-point
groups:

- `scrat.rule_packs`: published id `fca/crypto-promotions` →
  `scrat_fca_crypto.pack:rule_pack`. The `scrat rules list` and
  `scrat rules show` CLI commands and the `/v1/rules` server endpoint pick
  it up automatically.
- `scrat.scenario_suites`: published id `fca-crypto` →
  `scrat_fca_crypto.scenarios:all_scenarios`. `scrat scenarios run --suite
  fca-crypto` runs the full 18-scenario regression matrix.

## What's in the pack

- **Domain model** (`scrat_fca_crypto.model`) — `Promotion`, `Client`,
  `Investment`, `Categorisation`, `CoolingOff`, `Appropriateness`, the
  jurisdiction enums, plus `applicable_jurisdictions` for residency-aware
  scoping.
- **Fact builders** (`scrat_fca_crypto.facts`) — translate the model into
  ground Datalog facts, with every threshold (10% net-asset cap,
  24-hour cooling-off, 12-month categorisation expiry) computed once and
  surfaced as a boolean fact.
- **Rule encoders** (`scrat_fca_crypto.rules`) — Horn clauses for each
  jurisdiction with citations to specific COBS/MiCA articles or SEC
  sections.
- **Verifier** (`scrat_fca_crypto.verifier`) —
  `MultiJurisdictionVerifier` runs each applicable rule pack independently
  against the same fact base, producing a per-regime verdict + an
  aggregated `compliant = AND(regimes)` view.
- **Conflict detection** (`scrat_fca_crypto.conflicts`) — surfaces
  divergent verdicts and overlapping demands across the three regimes,
  with a `strictest_wins` resolver.
- **Provenance** (`scrat_fca_crypto.provenance`) — content-hashed
  rule packs and replayable proof artifacts, building on the
  domain-agnostic primitives in `scrat_core.provenance`.
- **Scenarios** (`scrat_fca_crypto.scenarios`) — 18 named scenarios
  spanning the categorisation × jurisdiction × product × edge-case grid,
  each with its expected per-regime verdict so the suite fails loudly when
  rule encoding drifts.

## Run the demo

```bash
python -m scrat_fca_crypto
```

Walks the full scenario matrix, prints per-jurisdiction verdicts, detects
cross-jurisdiction conflicts, persists every proof to disk, and replays
one persisted proof to demonstrate reproducibility.

## License

Dual-licensed under MIT or Apache 2.0 — your choice.
