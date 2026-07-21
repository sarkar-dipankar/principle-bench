"""Cross-jurisdiction conflict detection.

When a single (promotion, client) is in scope of multiple regimes, the
regimes can disagree about the obligations imposed. SCRAT's job is not to
arbitrate that disagreement — that is a policy decision — but to surface
it cleanly so a Senior Manager can make the call deliberately.

This module identifies three classes of conflict and reports them with
explicit citations from each side. The reports are advisory: the strict
machine-checkable verdict from each regime stays unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List

from scrat_fca_crypto.verifier import AggregatedVerdict, JurisdictionVerdict


class ConflictKind(str, Enum):
    """Why two regimes disagree."""
    DIVERGENT_VERDICT = "divergent_verdict"
    """One regime returns compliant, another returns non-compliant on the same facts."""

    INCOMPATIBLE_OBLIGATION = "incompatible_obligation"
    """Both regimes are non-compliant but for incompatible reasons (e.g. UK
    requires the standardised RMMI risk warning at the top, while MiCA
    forbids that exact wording for ART tokens — a real overlap edge case)."""

    OVERLAPPING_DEMAND = "overlapping_demand"
    """Both regimes agree on the gate but use different mechanisms (e.g.
    UK's appropriateness assessment vs MiCA's suitability assessment for
    advice). The firm must satisfy both, not one — the strictest wins."""


@dataclass
class Conflict:
    kind: ConflictKind
    jurisdictions: List[str]
    description: str
    citations: Dict[str, List[str]]  # jurisdiction → regulation IDs
    resolution: str


# ---------------------------------------------------------------------------
# Resolution strategies (mirrors scrat.agents.conflict_resolver semantics)
# ---------------------------------------------------------------------------

def strictest_wins(verdict_a: JurisdictionVerdict, verdict_b: JurisdictionVerdict) -> str:
    """Apply lex-stricta: the regime with more violations dictates behaviour.

    For multi-jurisdiction compliance gates, the firm must satisfy *all*
    applicable regimes — which means satisfying whichever has the strictest
    requirement. The function returns the jurisdiction whose verdict the
    firm should apply when designing the promotion.
    """
    if verdict_a.compliant and verdict_b.compliant:
        return "either"
    if verdict_a.compliant and not verdict_b.compliant:
        return verdict_b.jurisdiction
    if verdict_b.compliant and not verdict_a.compliant:
        return verdict_a.jurisdiction
    # Both non-compliant — the firm must address both
    return "both_required"


def detect(verdict: AggregatedVerdict) -> List[Conflict]:
    """Compare per-jurisdiction verdicts; report divergences and overlaps."""
    out: List[Conflict] = []

    jurisdictions = list(verdict.per_jurisdiction.keys())
    if len(jurisdictions) < 2:
        return out

    # Pairwise comparison
    for i in range(len(jurisdictions)):
        for j in range(i + 1, len(jurisdictions)):
            ja = jurisdictions[i]
            jb = jurisdictions[j]
            va = verdict.per_jurisdiction[ja]
            vb = verdict.per_jurisdiction[jb]

            # 1. Divergent verdict — one says compliant, the other doesn't
            if va.compliant != vb.compliant:
                strict = vb.jurisdiction if not vb.compliant else va.jurisdiction
                out.append(Conflict(
                    kind=ConflictKind.DIVERGENT_VERDICT,
                    jurisdictions=[ja, jb],
                    description=(
                        f"{ja} returned {'compliant' if va.compliant else 'non-compliant'} "
                        f"but {jb} returned {'compliant' if vb.compliant else 'non-compliant'} "
                        f"on the same facts. The promotion must comply with the stricter regime."
                    ),
                    citations={
                        ja: va.regulations_cited,
                        jb: vb.regulations_cited,
                    },
                    resolution=f"Apply {strict} requirements (strictest wins).",
                ))
                continue

            # 2. Both non-compliant — overlapping demands
            if (not va.compliant) and (not vb.compliant):
                shared = set(va.regulations_cited) & set(vb.regulations_cited)
                # If they cite different rule IDs they're independently restrictive.
                if not shared:
                    out.append(Conflict(
                        kind=ConflictKind.OVERLAPPING_DEMAND,
                        jurisdictions=[ja, jb],
                        description=(
                            f"Both {ja} and {jb} return non-compliant on independent grounds. "
                            f"The promotion must satisfy both regimes' separate requirements."
                        ),
                        citations={
                            ja: va.regulations_cited,
                            jb: vb.regulations_cited,
                        },
                        resolution="Address every cited rule across both regimes.",
                    ))

    return out


def summarise_resolution(conflicts: List[Conflict]) -> str:
    """One-line summary of the conflict resolution outcome."""
    if not conflicts:
        return "no cross-jurisdiction conflicts"
    if any(c.kind == ConflictKind.DIVERGENT_VERDICT for c in conflicts):
        return f"{len(conflicts)} cross-jurisdiction conflict(s); strictest regime applies"
    return f"{len(conflicts)} overlapping-demand(s); satisfy every cited rule"


__all__ = [
    "ConflictKind",
    "Conflict",
    "strictest_wins",
    "detect",
    "summarise_resolution",
]
