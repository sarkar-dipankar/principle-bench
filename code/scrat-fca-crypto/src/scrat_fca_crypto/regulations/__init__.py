"""Regulation corpora for the multi-jurisdiction crypto compliance pack.

Three JSON rule packs, one per regulatory regime. Each pack is content-hashed
when a proof is generated (see :mod:`scrat_fca_crypto.provenance`) so proofs
reference the exact corpus version that produced them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent

UK_FCA_PATH = HERE / "uk_fca.json"
EU_MICA_PATH = HERE / "eu_mica.json"
US_SEC_PATH = HERE / "us_sec.json"

JURISDICTION_PATHS: Dict[str, Path] = {
    "uk_fca": UK_FCA_PATH,
    "eu_mica": EU_MICA_PATH,
    "us_sec": US_SEC_PATH,
}


def load_jurisdiction(jurisdiction: str) -> Dict[str, Any]:
    """Load a single jurisdiction's rule pack as a parsed dict."""
    path = JURISDICTION_PATHS[jurisdiction]
    return json.loads(path.read_text())


def load_all() -> Dict[str, Dict[str, Any]]:
    """Load all three rule packs keyed by jurisdiction."""
    return {j: load_jurisdiction(j) for j in JURISDICTION_PATHS}


def all_rule_ids() -> List[str]:
    """Stable union of every rule ID across all jurisdictions."""
    out: List[str] = []
    for pack in load_all().values():
        for rule in pack["rules"]:
            out.append(rule["id"])
    return sorted(out)


__all__ = [
    "JURISDICTION_PATHS",
    "UK_FCA_PATH",
    "EU_MICA_PATH",
    "US_SEC_PATH",
    "load_jurisdiction",
    "load_all",
    "all_rule_ids",
]
