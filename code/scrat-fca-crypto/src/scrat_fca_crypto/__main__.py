"""Runnable demo for the multi-jurisdiction crypto compliance suite.

    python -m examples.fca_crypto_compliance

Walks through the full scenario matrix, prints per-jurisdiction verdicts,
detects cross-jurisdiction conflicts, persists every proof to disk, and
replays one persisted proof to demonstrate reproducibility.
"""

from __future__ import annotations

import json
import shutil
import textwrap
from pathlib import Path
from typing import List

from . import conflicts as conflict_mod
from . import provenance, scenarios
from .verifier import AggregatedVerdict, MultiJurisdictionVerifier


PROOF_DIR = Path(__file__).resolve().parent / "_proofs"
WIDTH = 88


# ──────────────────────────────────────────────────────────────────────────
# Rendering
# ──────────────────────────────────────────────────────────────────────────

def _hr(char: str = "─") -> str:
    return char * WIDTH


def _render_jurisdiction(verdict, indent: str = "    ") -> str:
    out: List[str] = []
    label = verdict.jurisdiction.upper().replace("_", " ")
    status = "✓ COMPLIANT" if verdict.compliant else "✗ NON-COMPLIANT"
    out.append(f"{indent}[{label}] {status}  "
               f"({verdict.rules_evaluated} rules evaluated, "
               f"{len(verdict.violations)} violations)")
    for v in verdict.violations:
        out.append(f"{indent}  • [{v['regulation_id']}] {v['predicate']}")
    return "\n".join(out)


def _render_scenario(scenario, verdict: AggregatedVerdict, conflicts) -> str:
    out: List[str] = []
    out.append("")
    out.append(_hr("═"))
    out.append(f" {scenario.name}")
    out.append(_hr("═"))
    out.append(textwrap.fill(scenario.description, width=WIDTH,
                             initial_indent=" ", subsequent_indent=" "))
    if scenario.notes:
        out.append("")
        out.append(textwrap.fill(f"NOTE: {scenario.notes}", width=WIDTH,
                                 initial_indent=" ", subsequent_indent=" "))
    out.append("")
    out.append(f" promotion: {scenario.promotion.id} ({scenario.promotion.channel.value})  "
               f"products={[p.value for p in scenario.promotion.product_types]}")
    out.append(f" client   : {scenario.client.id}  "
               f"residence=" + (
                   "+".join(filter(None, [
                       "UK" if scenario.client.uk_resident else "",
                       "EU" if scenario.client.eu_resident else "",
                       "US" if scenario.client.us_person else "",
                   ])) or "none"
               ) + f"  retail={scenario.client.is_retail}")
    out.append(f" applies  : {', '.join(verdict.applicable_jurisdictions)}")
    out.append(f" verdict  : "
               f"{'✓ COMPLIANT (all regimes)' if verdict.compliant else '✗ NON-COMPLIANT'}  "
               f"total_violations={verdict.total_violations}")
    out.append("")
    for jurisdiction in verdict.applicable_jurisdictions:
        if jurisdiction in verdict.per_jurisdiction:
            out.append(_render_jurisdiction(verdict.per_jurisdiction[jurisdiction]))
            out.append("")

    if conflicts:
        out.append(" Cross-jurisdiction conflicts:")
        for c in conflicts:
            out.append(f"   ⚠ {c.kind.value}: {' vs '.join(c.jurisdictions)}")
            out.append(textwrap.fill(c.description, width=WIDTH - 6,
                                     initial_indent="     ", subsequent_indent="     "))
            for jurisdiction, regs in c.citations.items():
                if regs:
                    out.append(f"     {jurisdiction}: {', '.join(regs)}")
            out.append(f"     → {c.resolution}")
        out.append("")

    return "\n".join(out)


# ──────────────────────────────────────────────────────────────────────────
# Expectation check
# ──────────────────────────────────────────────────────────────────────────

def _check_expectations(scenario, verdict: AggregatedVerdict) -> bool:
    if verdict.compliant != scenario.expected_aggregate_compliant:
        return False
    for jurisdiction, expected in scenario.expected.items():
        actual = verdict.per_jurisdiction.get(jurisdiction)
        if actual is None:
            return False
        if actual.compliant != expected["compliant"]:
            return False
        actual_violations = {v["predicate"] for v in actual.violations}
        if actual_violations != set(expected["violations"]):
            return False
    return True


# ──────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────

def main() -> int:
    print()
    print(_hr("═"))
    print(" SCRAT · multi-jurisdiction cryptoasset financial-promotion compliance")
    print(_hr("═"))

    # Print rule-pack digests
    digests = provenance.rule_pack_digests()
    print(" Rule-pack content digests (SHA-256, first 16 chars):")
    for j, h in digests.items():
        print(f"   {j:<10} {h[:16]}")

    # Clean proof directory
    if PROOF_DIR.exists():
        shutil.rmtree(PROOF_DIR)

    verifier = MultiJurisdictionVerifier()
    suite = scenarios.all_scenarios()

    passed_count = 0
    failed_scenarios: List[str] = []
    proof_paths: List[Path] = []
    last_proof_record = None

    for scenario in suite:
        verdict = verifier.verify(
            promotion=scenario.promotion,
            client=scenario.client,
            investment=scenario.investment,
            now=scenario.investment.attempted_at,
        )
        scenario_conflicts = conflict_mod.detect(verdict)
        print(_render_scenario(scenario, verdict, scenario_conflicts))

        # Check expectations
        if _check_expectations(scenario, verdict):
            passed_count += 1
        else:
            failed_scenarios.append(scenario.name)

        # Persist proof
        record = provenance.make_proof_record(
            verdict, scenario.promotion, scenario.client, scenario.investment,
        )
        path = provenance.write_proof(record, PROOF_DIR)
        proof_paths.append(path)
        last_proof_record = record

    # Summary
    print(_hr("═"))
    print(" SCENARIO SUMMARY")
    print(_hr("═"))
    print(f"   {passed_count}/{len(suite)} scenarios matched expectations")
    if failed_scenarios:
        print(f"   FAILURES:")
        for n in failed_scenarios:
            print(f"     - {n}")
    print(f"   Proofs persisted: {len(proof_paths)} → {PROOF_DIR.relative_to(PROOF_DIR.parent.parent.parent)}")

    # Cross-jurisdiction conflict roll-up
    print()
    print(_hr("═"))
    print(" CROSS-JURISDICTION CONFLICT ROLL-UP")
    print(_hr("═"))
    multi_juris = [s for s in suite if _applicable_count(s) > 1]
    print(f"   {len(multi_juris)} scenarios trigger multiple regimes")
    total_conflicts = 0
    for s in multi_juris:
        verdict = verifier.verify(s.promotion, s.client, s.investment, now=s.investment.attempted_at)
        cs = conflict_mod.detect(verdict)
        total_conflicts += len(cs)
        if cs:
            print(f"   • {s.name}: {conflict_mod.summarise_resolution(cs)}")
    print(f"   total conflicts detected: {total_conflicts}")

    # Replay demo
    print()
    print(_hr("═"))
    print(" REPLAY DEMO")
    print(_hr("═"))
    if last_proof_record is not None:
        replay_result = provenance.replay(last_proof_record)
        print(f"   replaying:        {last_proof_record['proof_id']}")
        print(f"   digests match:    {replay_result['digests_match']}")
        print(f"   verdict matches:  {replay_result['verdict_matches']}")
        print(f"   per-jurisdiction: {replay_result['per_jurisdiction_match']}")

    print()
    print(_hr("═"))
    print(f" exit: {0 if not failed_scenarios else 1}")
    print(_hr("═"))
    print()
    return 0 if not failed_scenarios else 1


def _applicable_count(s) -> int:
    from .model import applicable_jurisdictions
    return len(applicable_jurisdictions(s.client, s.promotion))


if __name__ == "__main__":
    raise SystemExit(main())
