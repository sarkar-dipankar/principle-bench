# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The `scrat-fca-crypto` package keeps its own changelog in
[`code/scrat-fca-crypto/CHANGELOG.md`](code/scrat-fca-crypto/CHANGELOG.md).

## [Unreleased]

### Added
- `eval.metrics` runs without scrat-core (ECE columns become nan), so `primary_metrics.csv` can be regenerated from `runs/` (#2).
- Principle-Bench, a four-axis (accuracy, paraphrase, adversarial, calibration)
  trustworthiness benchmark for LLM-as-judge in principle-based regulation.
- CECA engine code, run outputs and reproduction scripts for the SeT-LLM @ KDD 2026
  paper.
- Links to the arXiv paper (2608.14329) and the Hugging Face dataset, and arXiv
  entries in the citations.

### Changed
- Benchmark data, run outputs and paper text are licensed CC BY 4.0
  (`LICENSE-DATA`); code stays MIT OR Apache-2.0.
- README documents the known gaps and failed runs in the run outputs.

[Unreleased]: https://github.com/sarkar-dipankar/principle-bench/commits/main
