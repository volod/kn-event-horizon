"""Cited supply declarations: lifecycle status, compliance, trade and control.

Declared lifecycle status is the declaring source's claim, separate from identity lifecycle.
Compliance and trade rows state exactly one value each. Origin, trade classifications and control
are only ever declared: a derived, inferred or reported row is refused, so a headquarters country
or a shared brand can never become an origin or a parent.
"""

from collections.abc import Iterable
from typing import Any, ClassVar, Literal, Self

from pydantic import model_validator

from kn.identity.model import KnId
from kn.review.model import Text
from kn.supply.rows import Country, Declared, PartialDate

type LifecycleStatus = Literal[
    "research",
    "announced",
    "preview",
    "sampling",
    "active",
    "nrnd",
    "last_time_buy",
    "end_of_life",
    "obsolete",
]
type RohsStatus = Literal["compliant", "compliant_with_exemption", "not_compliant", "unknown"]
type ControlType = Literal["direct_parent", "ultimate_parent", "controlling_interest"]


class LifecycleDeclaration(Declared):
    """A lifecycle status as its source declares or reports it; identity lifecycle is separate.

    The status is a cited claim of the manufacturer or of a channel that reports it, never a
    status KN derives from stock, prices or silence.
    """

    TABLE: ClassVar[str] = "lifecycle_declarations"
    KEY: ClassVar[str] = "declaration_id"
    DECLARED: ClassVar[frozenset[str]] = frozenset({"declared", "reported"})
    subject_kn_id: KnId
    status: LifecycleStatus
    effective_date: PartialDate | None = None
    last_time_buy_date: PartialDate | None = None
    last_ship_date: PartialDate | None = None
    longevity_end_date: PartialDate | None = None
    notice_kn_id: KnId | None = None

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "status": self.status,
            "effective_date": self.effective_date,
            "last_time_buy_date": self.last_time_buy_date,
            "last_ship_date": self.last_ship_date,
            "longevity_end_date": self.longevity_end_date,
            "notice_kn_id": self.notice_kn_id,
        }


COMPLIANCE_VALUES = (
    "rohs_status",
    "reach_svhc",
    "halogen_free",
    "lead_free",
    "conflict_minerals_report",
    "material_declaration",
)


class ComplianceDeclaration(Declared):
    """Exactly one cited compliance statement; RoHS is stated per jurisdiction."""

    TABLE: ClassVar[str] = "compliance_declarations"
    KEY: ClassVar[str] = "declaration_id"
    DECLARED: ClassVar[frozenset[str]] = frozenset({"declared", "observed"})
    subject_kn_id: KnId
    jurisdiction: Country | None = None
    rohs_status: RohsStatus | None = None
    rohs_directive: Text | None = None
    reach_svhc: Text | None = None
    halogen_free: bool | None = None
    lead_free: bool | None = None
    conflict_minerals_report: Text | None = None
    material_declaration: Text | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        stated = [name for name in COMPLIANCE_VALUES if getattr(self, name) is not None]
        if len(stated) != 1:
            raise ValueError("a compliance declaration states exactly one value")
        if self.rohs_directive is not None and self.rohs_status is None:
            raise ValueError("a RoHS directive version qualifies a RoHS status")
        if self.rohs_status is not None and self.jurisdiction is None:
            raise ValueError("RoHS status is declared per jurisdiction")
        return self

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "jurisdiction": self.jurisdiction,
            "rohs_directive": self.rohs_directive,
            **{name: getattr(self, name) for name in COMPLIANCE_VALUES},
        }


TRADE_VALUES = ("country_of_origin", "export_classification", "tariff_code")


class TradeDeclaration(Declared):
    """One declared origin or classification in one jurisdiction; never inferred."""

    TABLE: ClassVar[str] = "trade_declarations"
    KEY: ClassVar[str] = "declaration_id"
    subject_kn_id: KnId
    jurisdiction: Country
    country_of_origin: Country | None = None
    export_classification: Text | None = None
    tariff_code: Text | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        if sum(getattr(self, name) is not None for name in TRADE_VALUES) != 1:
            raise ValueError("a trade declaration states exactly one value")
        return self

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "jurisdiction": self.jurisdiction,
            **{name: getattr(self, name) for name in TRADE_VALUES},
        }


class OrganizationControl(Declared):
    """A cited parent or control relation; never inferred from a shared name or brand."""

    TABLE: ClassVar[str] = "organization_control"
    KEY: ClassVar[str] = "control_id"
    subject_kn_id: KnId
    parent_kn_id: KnId
    control_type: ControlType
    as_of: PartialDate | None = None

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if self.subject_kn_id == self.parent_kn_id:
            raise ValueError("an organization does not control itself")
        return self

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "parent_kn_id": self.parent_kn_id,
            "control_type": self.control_type,
            "as_of": self.as_of,
        }


def declared_origin(
    declarations: Iterable[TradeDeclaration], subject_kn_id: str, jurisdiction: str
) -> str | None:
    """The newest declared country of origin in one jurisdiction; None when none is declared.

    Only declarations count. An organization's legal seat, a brand or a distributor's region is
    never read, so an undeclared origin stays unknown.
    """
    stated = [
        item
        for item in declarations
        if item.subject_kn_id == subject_kn_id
        and item.jurisdiction == jurisdiction
        and item.country_of_origin is not None
    ]
    newest = max(stated, key=lambda item: (item.observed_at, item.key), default=None)
    return None if newest is None else newest.country_of_origin
