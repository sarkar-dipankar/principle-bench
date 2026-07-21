"""Fact builders.

Translates the domain model (:mod:`scrat_fca_crypto.model`) into ground
Datalog facts for ``PythonDatalogBackend``. Every threshold (10% net-asset
cap, 24-hour cooling-off, 12-month categorisation expiry) is computed
*here*, in the fact builder, not as a Datalog comparison — the bundled
engine has no ``<`` operator. Localising threshold logic in one place is
also where you change "net assets cap is now 5%" without touching every
rule body.
"""

from __future__ import annotations

from datetime import datetime
from typing import List

from scrat_core import Fact

from scrat_fca_crypto.model import (
    Client,
    FCAClientCategory,
    Investment,
    ProductType,
    Promotion,
    SECClientCategory,
)

RESTRICTED_INVESTOR_CAP = 0.10


def _b(v: bool) -> str:
    return "true" if v else "false"


def build_promotion_facts(p: Promotion) -> List[Fact]:
    facts: List[Fact] = [
        Fact("promotion", (p.id,)),
        Fact("promotion_channel", (p.id, p.channel.value)),
        Fact("headline_warning_present", (p.id, _b(p.headline_warning_present))),
        Fact("warning_text_compliant", (p.id, _b(p.warning_text_compliant))),
        Fact("incentive_offered", (p.id, _b(p.incentive_offered))),
        Fact("incentive_contingent", (p.id, _b(p.incentive_contingent_on_investment))),
        Fact("fee_disclosure_present", (p.id, _b(p.fee_disclosure_present))),
        Fact("fair_clear_balanced", (p.id, _b(p.fair_clear_balanced))),
        Fact("identifiable_as_marketing", (p.id, _b(p.identifiable_as_marketing))),
        Fact("targets_uk", (p.id, _b(p.targets_uk))),
        Fact("targets_eu", (p.id, _b(p.targets_eu))),
        Fact("origin_us", (p.id, _b(p.origin_us))),
        Fact("white_paper_published", (p.id, _b(p.white_paper_published))),
        Fact("white_paper_referenced", (p.id, _b(p.white_paper_referenced))),
        Fact("nca_notification_made", (p.id, _b(p.nca_notification_made))),
        Fact("art_risk_warning_present", (p.id, _b(p.art_risk_warning_present))),
        Fact("paid_promotion", (p.id, _b(p.paid_promotion))),
        Fact("compensation_disclosed", (p.id, _b(p.compensation_disclosed))),
        Fact("general_solicitation", (p.id, _b(p.general_solicitation))),
        Fact("performance_advertised", (p.id, _b(p.performance_advertised))),
        Fact("performance_disclosures_compliant", (p.id, _b(p.performance_disclosures_compliant))),
        Fact("registration_filed", (p.id, _b(p.registration_filed))),
        Fact("exemption_applies", (p.id, _b(p.exemption_applies))),
        Fact("recommendation_made", (p.id, _b(p.recommendation_made))),
        Fact("communicator_authorised_uk", (p.id, _b(p.communicator_authorised_uk))),
        Fact("communicator_authorised_eu", (p.id, _b(p.communicator_authorised_eu))),
        Fact("broker_dealer", (p.id, _b(p.broker_dealer_us))),
        Fact("investment_adviser", (p.id, _b(p.investment_adviser_us))),
        Fact("smf16_assigned", (p.id, _b(p.smf16_assigned))),
        Fact("promotion_approver_traceable", (p.id, _b(p.promotion_approver_traceable))),
        Fact("compliance_record_retained", (p.id, _b(p.compliance_record_retained))),
    ]
    for product in p.product_types:
        facts.append(Fact("product_type", (p.id, product.value)))
    return facts


def build_client_facts(c: Client, now: datetime) -> List[Fact]:
    cat = c.categorisation
    cooling = c.cooling_off
    return [
        Fact("client", (c.id,)),
        Fact("is_retail", (c.id, _b(c.is_retail))),
        Fact("knowledge_score", (c.id, str(c.knowledge_score))),

        # Residency
        Fact("client_uk_resident", (c.id, _b(c.uk_resident))),
        Fact("client_eu_resident", (c.id, _b(c.eu_resident))),
        Fact("client_us_person", (c.id, _b(c.us_person))),

        # FCA categorisation state
        Fact("client_category", (c.id, cat.category.value)),
        Fact("categorisation_expired", (c.id, _b(cat.expired(now)))),
        Fact("client_uncategorised", (c.id, _b(cat.is_uncategorised()))),

        # FCA appropriateness
        Fact("appropriateness_assessed", (c.id, _b(c.appropriateness.assessed))),
        Fact("appropriateness_passed", (c.id, _b(c.appropriateness.passed))),

        # FCA personalised warning
        Fact("personalised_warning_shown", (c.id, _b(c.personalised_warning.shown))),
        Fact(
            "personalised_warning_acknowledged",
            (c.id, _b(c.personalised_warning.acknowledged)),
        ),

        # FCA first-time / cooling-off
        Fact("first_time_investor", (c.id, _b(c.first_time_investor))),
        Fact("cooling_off_complete", (c.id, _b(cooling.complete_for(now)))),

        # FCA Restricted Investor cap (pre-computed)
        Fact(
            "investment_share_exceeds_cap",
            (
                c.id,
                _b(
                    c.categorisation.category == FCAClientCategory.RESTRICTED_INVESTOR
                    and c.investment_share_of_net_assets > RESTRICTED_INVESTOR_CAP
                ),
            ),
        ),
        Fact("total_loss_capacity", (c.id, _b(c.total_loss_capacity))),

        # MiCA
        Fact("suitability_assessed", (c.id, _b(c.suitability_assessed))),
        Fact("suitability_passed", (c.id, _b(c.suitability_passed))),
        Fact(
            "pre_contractual_information_provided",
            (c.id, _b(c.pre_contractual_information_provided)),
        ),

        # SEC
        Fact("form_crs_delivered", (c.id, _b(c.form_crs_delivered))),
        Fact("sec_category", (c.id, cat.sec_category.value)),
        Fact(
            "accredited_investor",
            (c.id, _b(cat.sec_category == SECClientCategory.ACCREDITED)),
        ),
        Fact(
            "verification_documented",
            (c.id, _b(cat.accredited_verification_documented)),
        ),
    ]


def build_investment_facts(inv: Investment) -> List[Fact]:
    return [
        Fact("targets", (inv.promotion_id, inv.client_id)),
        Fact("attempt", (inv.promotion_id, inv.client_id)),
    ]


def build_all_facts(
    promotion: Promotion,
    client: Client,
    investment: Investment,
    now: datetime,
) -> List[Fact]:
    return (
        build_promotion_facts(promotion)
        + build_client_facts(client, now)
        + build_investment_facts(investment)
    )
