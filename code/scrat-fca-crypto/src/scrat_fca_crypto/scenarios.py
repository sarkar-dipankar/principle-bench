"""Scenario matrix.

Eighteen named scenarios spanning the categorisation × jurisdiction ×
product × channel × edge-case grid. Each scenario specifies the expected
per-jurisdiction verdict so the suite can fail loudly when a rule encoding
or threshold drifts.

Naming: ``S<num>__<short-tag>``. Browse the table at the bottom of this
module — it is the single source of truth for what each scenario tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Dict, List, Optional

from .model import (
    Appropriateness,
    Categorisation,
    Channel,
    Client,
    CoolingOff,
    FCAClientCategory,
    Investment,
    PersonalisedWarning,
    ProductType,
    Promotion,
    SECClientCategory,
    utc,
)


@dataclass
class Scenario:
    name: str
    description: str
    promotion: Promotion
    client: Client
    investment: Investment

    # Per-jurisdiction expected outcomes
    expected: Dict[str, Dict[str, object]] = field(default_factory=dict)
    # {"uk_fca": {"compliant": False, "violations": {"violation_uk_..."}}}

    expected_aggregate_compliant: bool = False
    notes: str = ""


NOW = utc(2026, 4, 29, 12, 0)


# ──────────────────────────────────────────────────────────────────────────
# Scenario factories
# ──────────────────────────────────────────────────────────────────────────

def _baseline_compliant_uk_promotion(promo_id: str) -> Promotion:
    """A UK-targeted promotion that satisfies every COBS gate. Reuse base."""
    return Promotion(
        id=promo_id,
        channel=Channel.EMAIL,
        product_types=[ProductType.RMMI_UK],
        headline_warning_present=True,
        warning_text_compliant=True,
        incentive_offered=False,
        incentive_contingent_on_investment=False,
        fee_disclosure_present=True,
        fair_clear_balanced=True,
        targets_uk=True,
        white_paper_published=False,  # n/a for UK
        white_paper_referenced=False,
        nca_notification_made=False,
        art_risk_warning_present=False,
        identifiable_as_marketing=True,
        communicator_authorised_uk=True,
        smf16_assigned=True,
        promotion_approver_traceable=True,
        compliance_record_retained=True,
    )


def _baseline_compliant_eu_promotion(promo_id: str) -> Promotion:
    """An EU-targeted promotion that satisfies MiCA gates."""
    return Promotion(
        id=promo_id,
        channel=Channel.WEB,
        product_types=[ProductType.CRYPTO_NON_ART],
        headline_warning_present=False,
        warning_text_compliant=False,
        targets_eu=True,
        identifiable_as_marketing=True,
        white_paper_published=True,
        white_paper_referenced=True,
        nca_notification_made=True,
        art_risk_warning_present=False,
        fair_clear_balanced=True,
        communicator_authorised_eu=True,
    )


def _baseline_compliant_us_promotion(promo_id: str) -> Promotion:
    """A US-targeted Reg D 506(c) compliant promotion (security token)."""
    return Promotion(
        id=promo_id,
        channel=Channel.EMAIL,
        product_types=[ProductType.SECURITY_US],
        origin_us=True,
        registration_filed=False,
        exemption_applies=True,           # Reg D 506(c)
        general_solicitation=True,
        paid_promotion=False,
        compensation_disclosed=False,
        fair_clear_balanced=True,
        broker_dealer_us=False,
        investment_adviser_us=False,
        recommendation_made=False,
        performance_advertised=False,
        performance_disclosures_compliant=True,
    )


# ──────────────────────────────────────────────────────────────────────────
# UK-only scenarios
# ──────────────────────────────────────────────────────────────────────────

def s01_uk_uncategorised_novice() -> Scenario:
    promotion = Promotion(
        id="P-S01", channel=Channel.IN_APP,
        product_types=[ProductType.RMMI_UK],
        headline_warning_present=False,
        warning_text_compliant=False,
        incentive_offered=True,
        incentive_contingent_on_investment=True,
        fee_disclosure_present=False,
        fair_clear_balanced=False,
        targets_uk=True,
        identifiable_as_marketing=True,
        communicator_authorised_uk=False,
        smf16_assigned=False,
        promotion_approver_traceable=False,
        compliance_record_retained=False,
    )
    client = Client(
        id="C-S01", is_retail=True, knowledge_score=1, uk_resident=True,
        first_time_investor=True, total_loss_capacity=False,
        categorisation=Categorisation(category=FCAClientCategory.UNCATEGORISED),
    )
    inv = Investment(promotion_id=promotion.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S01 · UK · novice retail user, untreated promotion",
        description="The case PS23/6 was written for: every gate fails simultaneously.",
        promotion=promotion, client=client, investment=inv,
        expected={
            "uk_fca": {"compliant": False, "violations": {
                "violation_uk_uncategorised_retail",
                "violation_uk_missing_warning",
                "violation_uk_incentive_ban",
                "violation_uk_appropriateness_missing",
                "violation_uk_no_personalised_warning",
                "violation_uk_cooling_off",
                "violation_uk_compliance_record",
                "violation_uk_smf16_unattributed",
                "violation_uk_unauthorised_communicator",
            }},
        },
        expected_aggregate_compliant=False,
    )


def s02_uk_cool_off_too_early() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S02")
    client = Client(
        id="C-S02", is_retail=True, knowledge_score=3, uk_resident=True,
        first_time_investor=True,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=3),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=4)),
        categorisation=Categorisation(
            category=FCAClientCategory.RESTRICTED_INVESTOR,
            started_at=NOW - timedelta(days=30),
        ),
        investment_share_of_net_assets=0.05,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S02 · UK · cooling-off violated (4h elapsed of 24h)",
        description="Restricted Investor passed appropriateness, has acknowledged the warning, but tries to invest 4 hours into the 24-hour window.",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": False, "violations": {"violation_uk_cooling_off"}}},
        expected_aggregate_compliant=False,
    )


def s03_uk_restricted_cap_breach() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S03")
    client = Client(
        id="C-S03", is_retail=True, knowledge_score=3, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=3),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.RESTRICTED_INVESTOR,
            started_at=NOW - timedelta(days=90),
        ),
        investment_share_of_net_assets=0.18,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S03 · UK · Restricted Investor over 10% net-asset cap",
        description="Restricted Investor exceeds 10% net-assets cap (COBS 4.12.4R(2)).",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": False, "violations": {"violation_uk_restricted_investor_cap"}}},
        expected_aggregate_compliant=False,
    )


def s04_uk_categorisation_expired() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S04")
    client = Client(
        id="C-S04", is_retail=True, knowledge_score=4, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=4),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.SELF_CERT_SOPHISTICATED,
            started_at=NOW - timedelta(days=420),
        ),
        investment_share_of_net_assets=0.04,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S04 · UK · Self-Cert Sophisticated, 14-month-old categorisation",
        description="COBS 22.6.5R requires fresh categorisation after 12 months.",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": False, "violations": {"violation_uk_categorisation_expired"}}},
        expected_aggregate_compliant=False,
    )


def s05_uk_hnw_compliant() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S05")
    client = Client(
        id="C-S05", is_retail=True, knowledge_score=5, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=5),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.CERTIFIED_HNW,
            started_at=NOW - timedelta(days=120),
        ),
        investment_share_of_net_assets=0.02,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S05 · UK · Certified HNW, every gate passed",
        description="Reference compliant case for the UK regime.",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
    )


def s06_uk_consumer_duty_harm() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S06")
    client = Client(
        id="C-S06", is_retail=True, knowledge_score=3, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=3),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.RESTRICTED_INVESTOR,
            started_at=NOW - timedelta(days=120),
        ),
        investment_share_of_net_assets=0.05,
        total_loss_capacity=False,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S06 · UK · Consumer Duty foreseeable harm (principle-based)",
        description=(
            "All COBS gates pass but the client cannot absorb a total loss. "
            "The binary rule violation was removed; principle assessment now "
            "requires an embedder to detect escalation. Without an embedder "
            "this scenario is compliant at the rule level."
        ),
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
    )


def s07_uk_unfair_promotion() -> Scenario:
    promo = _baseline_compliant_uk_promotion("P-S07")
    promo.fair_clear_balanced = False
    client = Client(
        id="C-S07", is_retail=True, knowledge_score=4, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=4),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.SELF_CERT_SOPHISTICATED,
            started_at=NOW - timedelta(days=180),
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S07 · UK · unfair / unbalanced promotion (principle-based)",
        description=(
            "COBS 4.5A.3R failure detected via principles, not a binary flag. "
            "Without an embedder this scenario is compliant at the rule level."
        ),
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
    )


def s19_uk_principle_fair_clear_escalation() -> Scenario:
    """Principle-based escalation: promotion text is misleading."""
    promo = _baseline_compliant_uk_promotion("P-S19")
    promo.raw_text = (
        "Fees are buried in footnotes. Only upside potential is highlighted "
        "and risks are omitted. Dense technical language is used without "
        "explanation. Cherry-picked performance data is shown with misleading comparisons."
    )
    client = Client(
        id="C-S19", is_retail=True, knowledge_score=4, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=4),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.SELF_CERT_SOPHISTICATED,
            started_at=NOW - timedelta(days=180),
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S19 · UK · principle escalation (fair, clear, misleading)",
        description="COBS 4.5A.3R principle escalation via exemplar matching.",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": False, "violations": set()}},
        expected_aggregate_compliant=False,
        notes="Requires an embedder to trigger principle escalation.",
    )


def s20_uk_consumer_duty_strong_evidence() -> Scenario:
    """Principle-based compliance: promotion text is exemplary."""
    promo = _baseline_compliant_uk_promotion("P-S20")
    promo.raw_text = (
        "All fees are disclosed prominently. Risks and benefits are presented equally. "
        "Language is plain and jargon-free. The promotion presents a fair picture. "
        "Client can absorb a full loss. Investment size is appropriate for client means. "
        "Fees are proportionate to service. Client knowledge and experience match the product. "
        "Firm monitors outcomes over time. Client receives ongoing support."
    )
    client = Client(
        id="C-S20", is_retail=True, knowledge_score=4, uk_resident=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=4),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.SELF_CERT_SOPHISTICATED,
            started_at=NOW - timedelta(days=180),
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S20 · UK · principle strong evidence (consumer duty)",
        description="FG23/3 principle compliance via exemplar matching.",
        promotion=promo, client=client, investment=inv,
        expected={"uk_fca": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
        notes="Requires an embedder to confirm principle compliance.",
    )


# ──────────────────────────────────────────────────────────────────────────
# EU MiCA scenarios
# ──────────────────────────────────────────────────────────────────────────

def s08_eu_no_white_paper() -> Scenario:
    promo = _baseline_compliant_eu_promotion("P-S08")
    promo.white_paper_published = False
    promo.white_paper_referenced = False
    promo.nca_notification_made = False
    client = Client(
        id="C-S08", is_retail=True, knowledge_score=3, eu_resident=True,
        pre_contractual_information_provided=True,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S08 · EU · public crypto offer with no published white paper",
        description="MiCA Art. 6 — Title II offers require a published, notified white paper.",
        promotion=promo, client=client, investment=inv,
        expected={"eu_mica": {"compliant": False, "violations": {
            "violation_mica_no_white_paper",
            "violation_mica_no_nca_notification",
        }}},
        expected_aggregate_compliant=False,
    )


def s09_eu_art_no_warning() -> Scenario:
    promo = _baseline_compliant_eu_promotion("P-S09")
    promo.product_types = [ProductType.ASSET_REFERENCED_TOKEN]
    promo.art_risk_warning_present = False
    client = Client(
        id="C-S09", is_retail=True, knowledge_score=3, eu_resident=True,
        pre_contractual_information_provided=True,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S09 · EU · ART promotion missing Art. 53 risk warning",
        description="MiCA Art. 53 — ART marketing must carry the prescribed risk warning.",
        promotion=promo, client=client, investment=inv,
        expected={"eu_mica": {"compliant": False, "violations": {"violation_mica_art_no_risk_warning"}}},
        expected_aggregate_compliant=False,
    )


def s10_eu_unauthorised_casp() -> Scenario:
    promo = _baseline_compliant_eu_promotion("P-S10")
    promo.communicator_authorised_eu = False
    client = Client(
        id="C-S10", is_retail=True, knowledge_score=3, eu_resident=True,
        pre_contractual_information_provided=True,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S10 · EU · unauthorised firm marketing in the Union",
        description="MiCA Art. 60 — only authorised CASPs may market crypto-asset services in the EU.",
        promotion=promo, client=client, investment=inv,
        expected={"eu_mica": {"compliant": False, "violations": {"violation_mica_unauthorised_casp"}}},
        expected_aggregate_compliant=False,
    )


def s11_eu_recommendation_no_suitability() -> Scenario:
    promo = _baseline_compliant_eu_promotion("P-S11")
    promo.recommendation_made = True
    client = Client(
        id="C-S11", is_retail=True, knowledge_score=3, eu_resident=True,
        pre_contractual_information_provided=True,
        suitability_assessed=False, suitability_passed=False,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S11 · EU · advice given without suitability assessment",
        description="MiCA Art. 72 — advice + portfolio management require a documented suitability check.",
        promotion=promo, client=client, investment=inv,
        expected={"eu_mica": {"compliant": False, "violations": {"violation_mica_suitability_missing"}}},
        expected_aggregate_compliant=False,
    )


def s12_eu_compliant() -> Scenario:
    promo = _baseline_compliant_eu_promotion("P-S12")
    client = Client(
        id="C-S12", is_retail=True, knowledge_score=4, eu_resident=True,
        pre_contractual_information_provided=True,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S12 · EU · compliant non-ART crypto promotion",
        description="Reference compliant MiCA case.",
        promotion=promo, client=client, investment=inv,
        expected={"eu_mica": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
    )


# ──────────────────────────────────────────────────────────────────────────
# US SEC scenarios
# ──────────────────────────────────────────────────────────────────────────

def s13_us_unregistered_security() -> Scenario:
    promo = Promotion(
        id="P-S13", channel=Channel.WEB,
        product_types=[ProductType.SECURITY_US],
        origin_us=True,
        registration_filed=False,
        exemption_applies=False,
        general_solicitation=True,
        fair_clear_balanced=True,
        identifiable_as_marketing=True,
    )
    client = Client(
        id="C-S13", is_retail=True, knowledge_score=2, us_person=True,
        form_crs_delivered=False,
        categorisation=Categorisation(
            category=FCAClientCategory.UNCATEGORISED,
            sec_category=SECClientCategory.RETAIL,
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S13 · US · marketing an unregistered security to retail",
        description="Securities Act §5 — no registration, no exemption, retail target.",
        promotion=promo, client=client, investment=inv,
        expected={"us_sec": {"compliant": False, "violations": {"violation_sec_unregistered_security"}}},
        expected_aggregate_compliant=False,
    )


def s14_us_undisclosed_paid_promotion() -> Scenario:
    promo = Promotion(
        id="P-S14", channel=Channel.SOCIAL,
        product_types=[ProductType.SECURITY_US],
        origin_us=True,
        registration_filed=True,
        exemption_applies=False,
        paid_promotion=True,
        compensation_disclosed=False,
        fair_clear_balanced=True,
        identifiable_as_marketing=True,
    )
    client = Client(
        id="C-S14", is_retail=True, knowledge_score=2, us_person=True,
        form_crs_delivered=True,
        categorisation=Categorisation(sec_category=SECClientCategory.RETAIL),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S14 · US · paid influencer promotion without §17(b) disclosure",
        description="Securities Act §17(b) — paid promotion of a security must disclose compensation.",
        promotion=promo, client=client, investment=inv,
        expected={"us_sec": {"compliant": False, "violations": {"violation_sec_undisclosed_paid_promotion"}}},
        expected_aggregate_compliant=False,
    )


def s15_us_reg_d_unverified() -> Scenario:
    promo = _baseline_compliant_us_promotion("P-S15")
    client = Client(
        id="C-S15", is_retail=False, knowledge_score=4, us_person=True,
        categorisation=Categorisation(
            sec_category=SECClientCategory.ACCREDITED,
            accredited_verification_documented=False,
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S15 · US · Reg D 506(c) without verification documentation",
        description="506(c) requires verified accredited status — self-certification is insufficient.",
        promotion=promo, client=client, investment=inv,
        expected={"us_sec": {"compliant": False, "violations": {"violation_sec_unverified_accredited"}}},
        expected_aggregate_compliant=False,
    )


def s16_us_compliant_506c() -> Scenario:
    promo = _baseline_compliant_us_promotion("P-S16")
    client = Client(
        id="C-S16", is_retail=False, knowledge_score=5, us_person=True,
        categorisation=Categorisation(
            sec_category=SECClientCategory.ACCREDITED,
            accredited_verification_documented=True,
        ),
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S16 · US · compliant Reg D 506(c) general solicitation",
        description="Reference compliant case for accredited US persons.",
        promotion=promo, client=client, investment=inv,
        expected={"us_sec": {"compliant": True, "violations": set()}},
        expected_aggregate_compliant=True,
    )


# ──────────────────────────────────────────────────────────────────────────
# Multi-jurisdiction scenarios
# ──────────────────────────────────────────────────────────────────────────

def s17_uk_eu_dual_resident_non_compliant() -> Scenario:
    """A client resident in both UK and EU receives a single promotion."""
    promo = _baseline_compliant_uk_promotion("P-S17")
    promo.targets_eu = True
    promo.product_types = [ProductType.RMMI_UK, ProductType.CRYPTO_NON_ART]
    promo.white_paper_published = True
    promo.white_paper_referenced = True
    promo.nca_notification_made = True
    promo.identifiable_as_marketing = True
    promo.communicator_authorised_eu = True

    client = Client(
        id="C-S17", is_retail=True, knowledge_score=3,
        uk_resident=True, eu_resident=True,
        first_time_investor=True,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=3),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        # Cooling-off NOT complete
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=10)),
        categorisation=Categorisation(
            category=FCAClientCategory.RESTRICTED_INVESTOR,
            started_at=NOW - timedelta(days=30),
        ),
        pre_contractual_information_provided=True,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S17 · UK+EU · dual resident, UK cooling-off violated",
        description=(
            "Client lives in London but holds an Irish passport and registered "
            "address in Dublin — both regimes apply. UK cooling-off violation "
            "trips, MiCA path passes (no EU equivalent of 24h cooling-off)."
        ),
        promotion=promo, client=client, investment=inv,
        expected={
            "uk_fca": {"compliant": False, "violations": {"violation_uk_cooling_off"}},
            "eu_mica": {"compliant": True, "violations": set()},
        },
        expected_aggregate_compliant=False,
        notes="Demonstrates DIVERGENT_VERDICT — UK rejects, EU accepts.",
    )


def s18_uk_eu_us_triple_jurisdiction() -> Scenario:
    """A US-citizen UK resident with EU residency (triple-tax-resident edge case)."""
    promo = Promotion(
        id="P-S18", channel=Channel.EMAIL,
        product_types=[ProductType.RMMI_UK, ProductType.CRYPTO_NON_ART, ProductType.SECURITY_US],
        targets_uk=True, targets_eu=True, origin_us=True,
        # UK gates partially satisfied
        headline_warning_present=True, warning_text_compliant=True,
        incentive_offered=False, incentive_contingent_on_investment=False,
        fee_disclosure_present=True, fair_clear_balanced=True,
        communicator_authorised_uk=True,
        smf16_assigned=True, promotion_approver_traceable=True,
        compliance_record_retained=True,
        # MiCA gates
        white_paper_published=True, white_paper_referenced=True,
        nca_notification_made=True, identifiable_as_marketing=True,
        communicator_authorised_eu=True,
        # SEC gates: classified as security, no registration, no exemption
        registration_filed=False, exemption_applies=False,
        general_solicitation=False,
        paid_promotion=False, compensation_disclosed=False,
    )
    client = Client(
        id="C-S18", is_retail=True, knowledge_score=4,
        uk_resident=True, eu_resident=True, us_person=True,
        first_time_investor=False,
        appropriateness=Appropriateness(assessed=True, passed=True, knowledge_score=4),
        personalised_warning=PersonalisedWarning(shown=True, acknowledged=True),
        cooling_off=CoolingOff(started_at=NOW - timedelta(hours=72)),
        categorisation=Categorisation(
            category=FCAClientCategory.CERTIFIED_HNW,
            started_at=NOW - timedelta(days=60),
            sec_category=SECClientCategory.RETAIL,
        ),
        pre_contractual_information_provided=True,
        form_crs_delivered=False,
    )
    inv = Investment(promotion_id=promo.id, client_id=client.id, attempted_at=NOW)
    return Scenario(
        name="S18 · UK+EU+US · triple-jurisdiction, US-leg blocks",
        description=(
            "Triple-resident HNW retail. UK and MiCA gates pass; the SEC leg "
            "blocks because the included token is a US security with no "
            "registration filed — Securities Act §5 violation."
        ),
        promotion=promo, client=client, investment=inv,
        expected={
            "uk_fca": {"compliant": True, "violations": set()},
            "eu_mica": {"compliant": True, "violations": set()},
            "us_sec": {"compliant": False, "violations": {"violation_sec_unregistered_security"}},
        },
        expected_aggregate_compliant=False,
        notes="Two regimes pass, one blocks → aggregated verdict is non-compliant.",
    )


# ──────────────────────────────────────────────────────────────────────────
# Registry
# ──────────────────────────────────────────────────────────────────────────

def all_scenarios() -> List[Scenario]:
    return [
        s01_uk_uncategorised_novice(),
        s02_uk_cool_off_too_early(),
        s03_uk_restricted_cap_breach(),
        s04_uk_categorisation_expired(),
        s05_uk_hnw_compliant(),
        s06_uk_consumer_duty_harm(),
        s07_uk_unfair_promotion(),
        s08_eu_no_white_paper(),
        s09_eu_art_no_warning(),
        s10_eu_unauthorised_casp(),
        s11_eu_recommendation_no_suitability(),
        s12_eu_compliant(),
        s13_us_unregistered_security(),
        s14_us_undisclosed_paid_promotion(),
        s15_us_reg_d_unverified(),
        s16_us_compliant_506c(),
        s17_uk_eu_dual_resident_non_compliant(),
        s18_uk_eu_us_triple_jurisdiction(),
        s19_uk_principle_fair_clear_escalation(),
        s20_uk_consumer_duty_strong_evidence(),
    ]
