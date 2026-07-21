"""Tests for the rule-pack factory + entry-point integration."""

from __future__ import annotations

import sys

if sys.version_info >= (3, 10):
    from importlib.metadata import entry_points
else:
    from importlib_metadata import entry_points  # type: ignore

import pytest

from scrat_core import discover_rule_packs, get_rule_pack
from scrat_fca_crypto import rule_pack
from scrat_fca_crypto.scenarios import all_scenarios


class TestRulePackFactory:
    def test_returns_dict_with_expected_keys(self):
        pack = rule_pack()
        assert isinstance(pack, dict)
        for key in [
            "id",
            "version",
            "title",
            "jurisdictions",
            "regulations",
            "rules_count",
            "verifier",
            "scenarios",
            "digests",
        ]:
            assert key in pack, f"missing key: {key}"

    def test_id_and_version(self):
        pack = rule_pack()
        assert pack["id"] == "fca/crypto-promotions"
        assert pack["version"] == "0.3.0"

    def test_three_jurisdictions(self):
        pack = rule_pack()
        assert set(pack["jurisdictions"]) == {"uk_fca", "eu_mica", "us_sec"}

    def test_each_regulation_carries_jurisdiction(self):
        pack = rule_pack()
        for r in pack["regulations"]:
            assert "jurisdiction" in r
            assert r["jurisdiction"] in {"uk_fca", "eu_mica", "us_sec"}

    def test_rules_count_matches_regulations(self):
        pack = rule_pack()
        assert pack["rules_count"] == len(pack["regulations"])
        assert pack["rules_count"] >= 30  # 31 across the three regimes

    def test_digests_keyed_by_jurisdiction(self):
        pack = rule_pack()
        assert set(pack["digests"].keys()) == {"uk_fca", "eu_mica", "us_sec"}
        for digest in pack["digests"].values():
            assert isinstance(digest, str)
            assert len(digest) == 64  # SHA-256 hex

    def test_verifier_is_class(self):
        pack = rule_pack()
        from scrat_fca_crypto.verifier import MultiJurisdictionVerifier

        assert pack["verifier"] is MultiJurisdictionVerifier

    def test_scenarios_factory_returns_list(self):
        pack = rule_pack()
        assert pack["scenarios"] is all_scenarios
        scenarios = pack["scenarios"]()
        assert isinstance(scenarios, list)
        assert len(scenarios) >= 18


class TestEntryPointRegistration:
    def test_pack_is_in_scrat_rule_packs_group(self):
        eps = entry_points()
        if hasattr(eps, "select"):
            group = list(eps.select(group="scrat.rule_packs"))
        else:
            group = list(eps.get("scrat.rule_packs", []))
        names = [ep.name for ep in group]
        assert "fca/crypto-promotions" in names

    def test_scenarios_in_scrat_scenario_suites_group(self):
        eps = entry_points()
        if hasattr(eps, "select"):
            group = list(eps.select(group="scrat.scenario_suites"))
        else:
            group = list(eps.get("scrat.scenario_suites", []))
        names = [ep.name for ep in group]
        assert "fca-crypto" in names

    def test_discover_via_scrat_core_registry(self):
        packs = discover_rule_packs()
        assert "fca/crypto-promotions" in packs

    def test_get_rule_pack_via_registry(self):
        pack = get_rule_pack("fca/crypto-promotions")
        assert pack["id"] == "fca/crypto-promotions"
        assert pack["rules_count"] >= 30
