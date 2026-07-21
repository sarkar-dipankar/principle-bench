"""Rule encoders.

Each function returns a list of Horn clauses encoding one jurisdiction's
rules. Clause ``Rule.source`` is the regulation ID — the citation that
appears alongside any derived violation. Clause heads use the predicate
``violation_<name>(PROMO, CLIENT)`` so the verifier can collect violations
uniformly across jurisdictions.

The encoding is intentionally exhaustive over the rule corpus: every rule
in the JSON pack has at least one clause here, and several have multiple
clauses (e.g. headline-warning *missing* and headline-warning *non-compliant*
are different violation predicates citing the same regulation).
"""

from __future__ import annotations

from typing import List

from scrat_core import Fact, Rule
from scrat_core.types import Principle, JurisdictionType, ExemplarCluster


# Map every violation-predicate name to the regulation ID that produced it.
# Used by the verifier to attach citations to derived violations.
VIOLATION_TO_REGULATION = {
    # ──── UK FCA ────
    "violation_uk_uncategorised_retail": "FCA_COBS_4_12_4R",
    "violation_uk_missing_warning": "FCA_COBS_4_12A_13R",
    "violation_uk_warning_not_compliant": "FCA_COBS_4_12A_13R",
    "violation_uk_no_personalised_warning": "FCA_COBS_4_12A_21R",
    "violation_uk_incentive_ban": "FCA_COBS_4_12A_22R",
    "violation_uk_appropriateness_missing": "FCA_COBS_4_12B_R",
    "violation_uk_appropriateness_failed": "FCA_COBS_4_12B_R",
    "violation_uk_cooling_off": "FCA_COBS_22_6_2R",
    "violation_uk_categorisation_expired": "FCA_COBS_22_6_5R",
    "violation_uk_restricted_investor_cap": "FCA_COBS_4_12_RESTRICTED_CAP",
    "violation_uk_compliance_record": "FCA_SYSC_6_1_1R",
    "violation_uk_smf16_unattributed": "FCA_SMCR_SMF16",
    "violation_uk_unauthorised_communicator": "FCA_PERG_8_37",
    # ──── EU MiCA ────
    "violation_mica_no_white_paper": "MICA_ART_6",
    "violation_mica_white_paper_not_referenced": "MICA_ART_7",
    "violation_mica_marketing_unfair": "MICA_ART_7",
    "violation_mica_unidentifiable_marketing": "MICA_ART_7",
    "violation_mica_no_nca_notification": "MICA_ART_8",
    "violation_mica_art_no_risk_warning": "MICA_ART_53",
    "violation_mica_best_interests": "MICA_ART_66",
    "violation_mica_no_pre_contractual_info": "MICA_ART_67",
    "violation_mica_suitability_missing": "MICA_ART_72",
    "violation_mica_suitability_failed": "MICA_ART_72",
    "violation_mica_unauthorised_casp": "MICA_ART_60_AUTHORISATION",
    # ──── US SEC ────
    "violation_sec_unregistered_security": "SEC_SECT_5",
    "violation_sec_undisclosed_paid_promotion": "SEC_SECT_17B",
    "violation_sec_unverified_accredited": "SEC_REG_D_506C",
    "violation_sec_reg_bi_breach": "SEC_REG_BI",
    "violation_sec_no_form_crs": "SEC_FORM_CRS",
    "violation_sec_marketing_rule_breach": "SEC_INVADV_206_4_1",
}


def _v(name: str) -> Fact:
    """Helper: build a violation head ``violation_<name>(PROMO, CLIENT)``."""
    return Fact(name, ("PROMO", "CLIENT"))


# ---------------------------------------------------------------------------
# UK FCA
# ---------------------------------------------------------------------------

def uk_fca_rules() -> List[Rule]:
    R = []

    # COBS 4.12.4R — uncategorised retail
    R.append(Rule(
        head=_v("violation_uk_uncategorised_retail"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("client_uncategorised", ("CLIENT", "true")),
        ],
        source="FCA_COBS_4_12_4R",
    ))

    # COBS 4.12A.13R — missing standardised warning
    R.append(Rule(
        head=_v("violation_uk_missing_warning"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("headline_warning_present", ("PROMO", "false")),
        ],
        source="FCA_COBS_4_12A_13R",
    ))

    # COBS 4.12A.13R — warning text non-compliant
    R.append(Rule(
        head=_v("violation_uk_warning_not_compliant"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("headline_warning_present", ("PROMO", "true")),
            Fact("warning_text_compliant", ("PROMO", "false")),
        ],
        source="FCA_COBS_4_12A_13R",
    ))

    # COBS 4.12A.21R — personalised warning not acknowledged
    R.append(Rule(
        head=_v("violation_uk_no_personalised_warning"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("personalised_warning_acknowledged", ("CLIENT", "false")),
        ],
        source="FCA_COBS_4_12A_21R",
    ))

    # COBS 4.12A.22R — incentive ban
    R.append(Rule(
        head=_v("violation_uk_incentive_ban"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("incentive_offered", ("PROMO", "true")),
            Fact("incentive_contingent", ("PROMO", "true")),
        ],
        source="FCA_COBS_4_12A_22R",
    ))

    # COBS 4.12B — appropriateness missing
    R.append(Rule(
        head=_v("violation_uk_appropriateness_missing"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("appropriateness_assessed", ("CLIENT", "false")),
        ],
        source="FCA_COBS_4_12B_R",
    ))

    # COBS 4.12B — appropriateness failed
    R.append(Rule(
        head=_v("violation_uk_appropriateness_failed"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("appropriateness_assessed", ("CLIENT", "true")),
            Fact("appropriateness_passed", ("CLIENT", "false")),
        ],
        source="FCA_COBS_4_12B_R",
    ))

    # COBS 22.6.2R — cooling-off violation
    R.append(Rule(
        head=_v("violation_uk_cooling_off"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("first_time_investor", ("CLIENT", "true")),
            Fact("cooling_off_complete", ("CLIENT", "false")),
        ],
        source="FCA_COBS_22_6_2R",
    ))

    # COBS 22.6.5R — categorisation expired
    R.append(Rule(
        head=_v("violation_uk_categorisation_expired"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("categorisation_expired", ("CLIENT", "true")),
        ],
        source="FCA_COBS_22_6_5R",
    ))

    # COBS 4.12.4R(2) — Restricted Investor cap
    R.append(Rule(
        head=_v("violation_uk_restricted_investor_cap"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("client_category", ("CLIENT", "restricted_investor")),
            Fact("investment_share_exceeds_cap", ("CLIENT", "true")),
        ],
        source="FCA_COBS_4_12_RESTRICTED_CAP",
    ))

    # SYSC 6.1.1R — compliance record retention
    R.append(Rule(
        head=_v("violation_uk_compliance_record"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("compliance_record_retained", ("PROMO", "false")),
        ],
        source="FCA_SYSC_6_1_1R",
    ))

    # SMCR / SMF16 — promotion approver traceable to a Senior Manager
    R.append(Rule(
        head=_v("violation_uk_smf16_unattributed"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("smf16_assigned", ("PROMO", "false")),
        ],
        source="FCA_SMCR_SMF16",
    ))

    # PERG 8.37 — communicator must be authorised
    R.append(Rule(
        head=_v("violation_uk_unauthorised_communicator"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_uk_resident", ("CLIENT", "true")),
            Fact("communicator_authorised_uk", ("PROMO", "false")),
        ],
        source="FCA_PERG_8_37",
    ))

    return R


# ---------------------------------------------------------------------------
# EU MiCA
# ---------------------------------------------------------------------------

def eu_mica_rules() -> List[Rule]:
    R = []

    # Art. 6 — white paper required for non-ART non-EMT public offers
    R.append(Rule(
        head=_v("violation_mica_no_white_paper"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "crypto_non_art")),
            Fact("white_paper_published", ("PROMO", "false")),
        ],
        source="MICA_ART_6",
    ))

    # Art. 7 — marketing communications must reference the white paper
    R.append(Rule(
        head=_v("violation_mica_white_paper_not_referenced"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "crypto_non_art")),
            Fact("white_paper_published", ("PROMO", "true")),
            Fact("white_paper_referenced", ("PROMO", "false")),
        ],
        source="MICA_ART_7",
    ))

    # Art. 7 — marketing must be fair, clear, not misleading
    R.append(Rule(
        head=_v("violation_mica_marketing_unfair"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("fair_clear_balanced", ("PROMO", "false")),
        ],
        source="MICA_ART_7",
    ))

    # Art. 7 — must be identifiable as marketing
    R.append(Rule(
        head=_v("violation_mica_unidentifiable_marketing"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("identifiable_as_marketing", ("PROMO", "false")),
        ],
        source="MICA_ART_7",
    ))

    # Art. 8 — NCA notification on request (treat as required hereto)
    R.append(Rule(
        head=_v("violation_mica_no_nca_notification"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "crypto_non_art")),
            Fact("nca_notification_made", ("PROMO", "false")),
        ],
        source="MICA_ART_8",
    ))

    # Art. 53 — ART risk warning required
    R.append(Rule(
        head=_v("violation_mica_art_no_risk_warning"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "asset_referenced")),
            Fact("art_risk_warning_present", ("PROMO", "false")),
        ],
        source="MICA_ART_53",
    ))

    # Art. 67 — pre-contractual information
    R.append(Rule(
        head=_v("violation_mica_no_pre_contractual_info"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("pre_contractual_information_provided", ("CLIENT", "false")),
        ],
        source="MICA_ART_67",
    ))

    # Art. 72 — suitability missing (for advice / portfolio management)
    R.append(Rule(
        head=_v("violation_mica_suitability_missing"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("recommendation_made", ("PROMO", "true")),
            Fact("suitability_assessed", ("CLIENT", "false")),
        ],
        source="MICA_ART_72",
    ))

    # Art. 72 — suitability failed
    R.append(Rule(
        head=_v("violation_mica_suitability_failed"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("recommendation_made", ("PROMO", "true")),
            Fact("suitability_assessed", ("CLIENT", "true")),
            Fact("suitability_passed", ("CLIENT", "false")),
        ],
        source="MICA_ART_72",
    ))

    # Art. 60 — CASP authorisation required
    R.append(Rule(
        head=_v("violation_mica_unauthorised_casp"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_eu_resident", ("CLIENT", "true")),
            Fact("communicator_authorised_eu", ("PROMO", "false")),
        ],
        source="MICA_ART_60_AUTHORISATION",
    ))

    return R


# ---------------------------------------------------------------------------
# US SEC
# ---------------------------------------------------------------------------

def us_sec_rules() -> List[Rule]:
    R = []

    # Securities Act §5 — unregistered security marketing
    # Triggers when product is a security AND no registration AND no exemption.
    R.append(Rule(
        head=_v("violation_sec_unregistered_security"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "security_us")),
            Fact("registration_filed", ("PROMO", "false")),
            Fact("exemption_applies", ("PROMO", "false")),
        ],
        source="SEC_SECT_5",
    ))

    # §17(b) — anti-touting: paid promotion without disclosure
    R.append(Rule(
        head=_v("violation_sec_undisclosed_paid_promotion"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "security_us")),
            Fact("paid_promotion", ("PROMO", "true")),
            Fact("compensation_disclosed", ("PROMO", "false")),
        ],
        source="SEC_SECT_17B",
    ))

    # Reg D 506(c) — general solicitation under the 506(c) exemption
    # requires verified accredited status. (Without exemption_applies=true
    # the offering is in Securities Act §5 territory, not 506(c).)
    R.append(Rule(
        head=_v("violation_sec_unverified_accredited"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("product_type", ("PROMO", "security_us")),
            Fact("exemption_applies", ("PROMO", "true")),
            Fact("general_solicitation", ("PROMO", "true")),
            Fact("verification_documented", ("CLIENT", "false")),
        ],
        source="SEC_REG_D_506C",
    ))

    # Reg BI — broker-dealer recommendation must be in customer's best interest
    R.append(Rule(
        head=_v("violation_sec_reg_bi_breach"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("broker_dealer", ("PROMO", "true")),
            Fact("recommendation_made", ("PROMO", "true")),
            Fact("fair_clear_balanced", ("PROMO", "false")),
        ],
        source="SEC_REG_BI",
    ))

    # Form CRS — broker-dealer / IA must deliver before retail engagement
    R.append(Rule(
        head=_v("violation_sec_no_form_crs"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("is_retail", ("CLIENT", "true")),
            Fact("broker_dealer", ("PROMO", "true")),
            Fact("form_crs_delivered", ("CLIENT", "false")),
        ],
        source="SEC_FORM_CRS",
    ))

    # IA Marketing Rule — performance advertising requires disclosures
    R.append(Rule(
        head=_v("violation_sec_marketing_rule_breach"),
        body=[
            Fact("targets", ("PROMO", "CLIENT")),
            Fact("client_us_person", ("CLIENT", "true")),
            Fact("investment_adviser", ("PROMO", "true")),
            Fact("performance_advertised", ("PROMO", "true")),
            Fact("performance_disclosures_compliant", ("PROMO", "false")),
        ],
        source="SEC_INVADV_206_4_1",
    ))

    return R


# ---------------------------------------------------------------------------
# UK FCA Principles (non-binary, exemplar-based)
# ---------------------------------------------------------------------------

def uk_fca_principles() -> List[Principle]:
    return [
        Principle(
            principle_id="PRINCIPLE_FAIR_CLEAR_NOT_MISLEADING",
            text="Financial promotions must be fair, clear, and not misleading",
            jurisdiction="uk_fca",
            jurisdiction_type=JurisdictionType.PRINCIPLE_BASED,
            clusters=[
                ExemplarCluster(
                    cluster_id="fee_clarity",
                    name="Fee clarity",
                    positive_exemplars=[
                        "All fees are disclosed prominently",
                        "Fee structure is transparent and easy to understand",
                    ],
                    negative_exemplars=[
                        "Fees are buried in footnotes",
                        "Fee information is vague or hidden",
                    ],
                    weight=0.25,
                ),
                ExemplarCluster(
                    cluster_id="risk_balance",
                    name="Risk balance",
                    positive_exemplars=[
                        "Risks and benefits are presented equally",
                        "A balanced view of potential downsides is given",
                    ],
                    negative_exemplars=[
                        "Only upside potential is highlighted",
                        "Risks are minimized or omitted",
                    ],
                    weight=0.25,
                ),
                ExemplarCluster(
                    cluster_id="language_accessibility",
                    name="Language accessibility",
                    positive_exemplars=[
                        "Language is plain and jargon-free",
                        "Intended audience can understand without specialist knowledge",
                    ],
                    negative_exemplars=[
                        "Dense technical language is used",
                        "Complex terms are not explained",
                    ],
                    weight=0.25,
                ),
                ExemplarCluster(
                    cluster_id="presentation_fairness",
                    name="Presentation fairness",
                    positive_exemplars=[
                        "The promotion presents a fair picture",
                        "No misleading comparisons are made",
                    ],
                    negative_exemplars=[
                        "Cherry-picked performance data is shown",
                        "Misleading comparisons are used",
                    ],
                    weight=0.25,
                ),
            ],
            escalation_threshold=0.6,
            source="FCA_COBS_4_5A_3R",
        ),
        Principle(
            principle_id="PRINCIPLE_CONSUMER_DUTY_FAIR_VALUE",
            text="A firm must act to deliver good outcomes for retail customers",
            jurisdiction="uk_fca",
            jurisdiction_type=JurisdictionType.PRINCIPLE_BASED,
            clusters=[
                ExemplarCluster(
                    cluster_id="loss_capacity",
                    name="Loss capacity",
                    positive_exemplars=[
                        "Client can absorb a total loss",
                        "Investment size is appropriate for client means",
                    ],
                    negative_exemplars=[
                        "Client cannot afford to lose the invested amount",
                        "Investment exceeds client's financial capacity",
                    ],
                    weight=0.30,
                ),
                ExemplarCluster(
                    cluster_id="fee_fairness",
                    name="Fee fairness",
                    positive_exemplars=[
                        "Fees are proportionate to service",
                        "Fee structure is clearly explained",
                    ],
                    negative_exemplars=[
                        "Fees are excessive or hidden",
                        "Fee structure obscures total cost",
                    ],
                    weight=0.20,
                ),
                ExemplarCluster(
                    cluster_id="appropriateness",
                    name="Appropriateness",
                    positive_exemplars=[
                        "Client's knowledge and experience match the product",
                        "Suitability assessment confirms fit",
                    ],
                    negative_exemplars=[
                        "Product is unsuitable for client's profile",
                        "No assessment of client's circumstances",
                    ],
                    weight=0.30,
                ),
                ExemplarCluster(
                    cluster_id="ongoing_duty",
                    name="Ongoing duty",
                    positive_exemplars=[
                        "Firm monitors outcomes over time",
                        "Client receives ongoing support",
                    ],
                    negative_exemplars=[
                        "No follow-up after sale",
                        "Client abandoned post-investment",
                    ],
                    weight=0.20,
                ),
            ],
            escalation_threshold=0.65,
            source="FCA_FG23_3_FAIR_VALUE",
        ),
    ]


# ---------------------------------------------------------------------------
# Dispatchers
# ---------------------------------------------------------------------------

def rules_for(jurisdiction: str) -> List[Rule]:
    if jurisdiction == "uk_fca":
        return uk_fca_rules()
    if jurisdiction == "eu_mica":
        return eu_mica_rules()
    if jurisdiction == "us_sec":
        return us_sec_rules()
    raise ValueError(f"unknown jurisdiction: {jurisdiction}")


def principles_for(jurisdiction: str) -> List[Principle]:
    if jurisdiction == "uk_fca":
        return uk_fca_principles()
    raise ValueError(f"unknown jurisdiction for principles: {jurisdiction}")


__all__ = [
    "VIOLATION_TO_REGULATION",
    "uk_fca_rules",
    "eu_mica_rules",
    "us_sec_rules",
    "rules_for",
    "uk_fca_principles",
    "principles_for",
]
