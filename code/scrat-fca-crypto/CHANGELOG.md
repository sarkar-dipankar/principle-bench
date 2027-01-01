# Changelog

All notable changes to `scrat-fca-crypto` are recorded here.

## [Unreleased]

### Fixed
- `eval.metrics` warns when a calibrator file is skipped instead of silently reporting nan (#8).

## [0.3.0] - 2026-04-29

Initial extraction of the FCA cryptoasset compliance demo from the legacy
`examples/fca_crypto_compliance` tree into a real, distributable package.

### Added
- `MultiJurisdictionVerifier` covering UK FCA (PS23/6 + COBS), EU MiCA
  (Reg 2023/1114), and US SEC (Securities Act + Reg BI + Reg D 506(c)).
- 31 Horn-clause rule encodings across the three jurisdictions, each
  tagged with the specific regulation ID for citation.
- 18 named scenarios (`S01..S18`) covering the categorisation ×
  jurisdiction × product × edge-case matrix, including dual-resident and
  triple-jurisdiction cases.
- Cross-jurisdiction conflict detection with `divergent_verdict`,
  `incompatible_obligation`, and `overlapping_demand` kinds plus a
  `strictest_wins` resolver.
- Content-hashed rule packs (regulations + encoded clauses) persisted as
  part of every proof; `replay()` re-executes a stored proof and asserts
  the recomputed verdict matches.
- Entry-point registrations:
  - `scrat.rule_packs`: `fca/crypto-promotions` →
    `scrat_fca_crypto.pack:rule_pack`
  - `scrat.scenario_suites`: `fca-crypto` →
    `scrat_fca_crypto.scenarios:all_scenarios`
- Runnable demo: `python -m scrat_fca_crypto`.

### Changed
- All imports rebased onto `scrat_core` (formerly
  `scrat.backends.python_native`).
- Provenance primitives delegate to `scrat_core.provenance`
  (`content_hash_rule_pack`, `to_jsonable`, `new_proof_id`, `write_proof`,
  `read_proof`); only the FCA-specific reconstruction path lives here.
