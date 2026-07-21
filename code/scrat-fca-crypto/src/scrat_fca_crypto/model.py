"""Domain model for the multi-jurisdiction compliance demo.

Captures the state a real cryptoasset firm tracks per (promotion, client)
pair, with explicit state machines for the parts of the FCA regime that have
temporal semantics (categorisation validity, cooling-off windows).

Design notes:

- ``Categorisation`` is a class-of-state, not a flag. A client's categorisation
  has a started_at timestamp and a 12-month validity window (FCA COBS 22.6.5R)
  — every fact builder derives ``categorisation_expired`` from these, so the
  Datalog rule body checks a single boolean.

- ``CoolingOff`` is similarly stateful. It starts when the personalised risk
  warning is shown (FCA COBS 4.12A.21R + COBS 22.6.2R) and completes 24 hours
  later. The ``progressed_at`` timestamp on the Investment indicates *when*
  the client tried to invest; ``CoolingOff.complete_for(now)`` is the
  derivation.

- ``ProductType`` is the classification lever. The same fact pattern triggers
  different rules depending on whether the asset is treated as an RMMI under
  UK law, a non-ART crypto-asset under MiCA, or a security under US law.

- Residency is not boolean. A client can be ``client_uk_resident=True`` AND
  ``client_eu_resident=False`` (post-Brexit standard case), or all three
  combinations of UK/EU/US residency that determine which rule packs apply.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import List, Optional


# ---------------------------------------------------------------------------
# Enums and classifications
# ---------------------------------------------------------------------------

class ProductType(str, Enum):
    """How the asset is classified across the three regimes.

    The same on-chain token can have all three classifications simultaneously:
    e.g. a Layer-1 token is an ``RMMI`` under FCA, a non-ART non-EMT
    crypto-asset under MiCA, and an "unsettled-but-likely-non-security"
    under SEC guidance. The classification is supplied as input — SCRAT does
    not adjudicate Howey or whether something is an EMT.
    """
    RMMI_UK = "rmmi_uk"                          # UK Restricted Mass Market Investment
    CRYPTO_NON_ART = "crypto_non_art"            # MiCA Title II: non-ART, non-EMT
    ASSET_REFERENCED_TOKEN = "asset_referenced"  # MiCA Title III ART
    EMT = "emt"                                  # MiCA Title IV E-Money Token
    SECURITY_US = "security_us"                  # SEC Howey-classified security
    UNSETTLED_US = "unsettled_us"                # SEC classification unresolved


class Channel(str, Enum):
    EMAIL = "email"
    IN_APP = "in_app"
    WEB = "web"
    PUSH = "push"
    SMS = "sms"
    SOCIAL = "social"


class FCAClientCategory(str, Enum):
    UNCATEGORISED = "uncategorised"
    RESTRICTED_INVESTOR = "restricted_investor"
    SELF_CERT_SOPHISTICATED = "self_cert_sophisticated"
    CERTIFIED_SOPHISTICATED = "certified_sophisticated"
    CERTIFIED_HNW = "certified_hnw"
    PROFESSIONAL = "professional"
    ELIGIBLE_COUNTERPARTY = "eligible_counterparty"


class SECClientCategory(str, Enum):
    RETAIL = "retail"
    ACCREDITED = "accredited"
    QUALIFIED_INSTITUTIONAL = "qualified_institutional"


# ---------------------------------------------------------------------------
# State machines
# ---------------------------------------------------------------------------

@dataclass
class Categorisation:
    """FCA categorisation lifecycle.

    A client is categorised at ``started_at`` and the categorisation expires
    after 12 months (COBS 22.6.5R). Methods derive the boolean facts that
    appear in Datalog.
    """
    category: FCAClientCategory = FCAClientCategory.UNCATEGORISED
    started_at: Optional[datetime] = None
    sec_category: SECClientCategory = SECClientCategory.RETAIL
    accredited_verification_documented: bool = False

    def expired(self, now: datetime) -> bool:
        """COBS 22.6.5R: 12-month validity."""
        if self.started_at is None:
            return self.category != FCAClientCategory.UNCATEGORISED
        return (now - self.started_at) > timedelta(days=365)

    def is_uncategorised(self) -> bool:
        return self.category == FCAClientCategory.UNCATEGORISED


@dataclass
class CoolingOff:
    """COBS 22.6.2R: 24-hour cooling-off from personalised warning."""
    started_at: Optional[datetime] = None
    duration: timedelta = field(default_factory=lambda: timedelta(hours=24))

    def complete_for(self, attempt_at: datetime) -> bool:
        if self.started_at is None:
            return False
        return (attempt_at - self.started_at) >= self.duration

    def hours_remaining(self, now: datetime) -> float:
        if self.started_at is None:
            return self.duration.total_seconds() / 3600
        elapsed = (now - self.started_at).total_seconds() / 3600
        return max(0.0, (self.duration.total_seconds() / 3600) - elapsed)


@dataclass
class Appropriateness:
    """COBS 4.12B (FCA) / Art. 72 MiCA — knowledge & experience assessment."""
    assessed: bool = False
    passed: bool = False
    knowledge_score: int = 0  # 1-5
    completed_at: Optional[datetime] = None


@dataclass
class PersonalisedWarning:
    """COBS 4.12A.21R — named risk warning with positive acknowledgement."""
    shown: bool = False
    acknowledged: bool = False
    shown_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Top-level domain types
# ---------------------------------------------------------------------------

@dataclass
class Client:
    """The recipient of a promotion.

    Residency is independent across jurisdictions: a UK national living in
    Berlin who summers in New York is plausibly all three at once.
    """
    id: str
    is_retail: bool = True
    knowledge_score: int = 3

    # Residency (drives which rule packs apply)
    uk_resident: bool = False
    eu_resident: bool = False
    us_person: bool = False

    # FCA-specific
    categorisation: Categorisation = field(default_factory=Categorisation)
    appropriateness: Appropriateness = field(default_factory=Appropriateness)
    personalised_warning: PersonalisedWarning = field(default_factory=PersonalisedWarning)
    cooling_off: CoolingOff = field(default_factory=CoolingOff)
    first_time_investor: bool = True
    investment_share_of_net_assets: float = 0.0   # 0–1
    total_loss_capacity: bool = True

    # MiCA-specific
    suitability_assessed: bool = False
    suitability_passed: bool = False
    pre_contractual_information_provided: bool = False

    # SEC-specific
    form_crs_delivered: bool = False


@dataclass
class Promotion:
    """A direct-offer financial promotion under review."""
    id: str
    channel: Channel
    product_types: List[ProductType] = field(default_factory=list)

    # FCA / Consumer Duty mechanics
    headline_warning_present: bool = False
    warning_text_compliant: bool = False
    incentive_offered: bool = False
    incentive_contingent_on_investment: bool = False
    fee_disclosure_present: bool = False
    fair_clear_balanced: bool = True

    # Targeting
    targets_uk: bool = False
    targets_eu: bool = False
    origin_us: bool = False

    # MiCA mechanics
    white_paper_published: bool = False
    white_paper_referenced: bool = False
    nca_notification_made: bool = False
    art_risk_warning_present: bool = False
    identifiable_as_marketing: bool = True

    # SEC mechanics
    paid_promotion: bool = False
    compensation_disclosed: bool = False
    general_solicitation: bool = False
    performance_advertised: bool = False
    performance_disclosures_compliant: bool = True
    registration_filed: bool = False
    exemption_applies: bool = False
    recommendation_made: bool = False

    # Issuer/communicator
    communicator_authorised_uk: bool = False
    communicator_authorised_eu: bool = False
    broker_dealer_us: bool = False
    investment_adviser_us: bool = False

    # Compliance attribution
    smf16_assigned: bool = False
    promotion_approver_traceable: bool = False
    compliance_record_retained: bool = False

    # Raw text for principle-based assessment
    raw_text: str = ""


@dataclass
class Investment:
    """The action a client is attempting at a specific moment."""
    promotion_id: str
    client_id: str
    attempted_at: datetime


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Construct a timezone-aware UTC datetime — keeps temporal facts unambiguous."""
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def applicable_jurisdictions(client: Client, promotion: Promotion) -> List[str]:
    """Which rule packs apply to this (client, promotion) pair.

    Logic: territoriality is a function of *both* the client's residency
    and the promotion's targeting. A UK firm targeting UK clients triggers
    UK rules; the same firm running a Reg D 506(c) raise to verified
    accredited US persons triggers SEC rules; a CASP authorised in Germany
    marketing in France triggers MiCA. A multi-jurisdiction promotion
    triggers each applicable regime simultaneously.
    """
    out: List[str] = []
    if client.uk_resident or promotion.targets_uk:
        out.append("uk_fca")
    if client.eu_resident or promotion.targets_eu:
        out.append("eu_mica")
    if client.us_person or promotion.origin_us:
        out.append("us_sec")
    return out
