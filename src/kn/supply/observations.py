"""Claim-backed supply rows: offer time series, links, categories and substitute relations.

Each row keeps the source version that stated it, so readings never overwrite each other: a new
observation is a new row. Prices, stock and lead times form the offer's time series, keyed by
`series_key`. Substitutes are relations that never merge identities.
"""

from typing import Any, ClassVar, Literal, Self

from pydantic import model_validator

from kn.identity.model import KnId
from kn.keys.registry import Digest
from kn.review.model import Text
from kn.supply.rows import Count, Currency, NonNegativeAmount, Observed, PartialDate, PositiveCount

type CustomerClass = Literal["list", "account", "contract"]
type StockKind = Literal["on_hand", "factory", "on_order"]
type MediaKind = Literal["image", "diagram", "video"]
type DeclaredBy = Literal["manufacturer", "distributor", "aggregator", "analyst"]
type SubstituteKind = Literal["drop_in", "functional_equivalent", "upgrade", "cross_reference"]


class PriceBreak(Observed):
    """One price break: quantity, exact unit price, currency and observed time are required."""

    TABLE: ClassVar[str] = "price_observations"
    KEY: ClassVar[str] = "price_id"
    LABEL: ClassVar[str] = "price"
    offer_kn_id: KnId
    quantity: PositiveCount
    unit_price: NonNegativeAmount
    currency: Currency
    customer_class: CustomerClass
    tax_basis: Text | None = None

    def series_key(self) -> tuple[object, ...]:
        return (self.TABLE, self.offer_kn_id, self.quantity, self.currency, self.customer_class)

    def content(self) -> dict[str, Any]:
        return {
            "offer_kn_id": self.offer_kn_id,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "currency": self.currency,
            "customer_class": self.customer_class,
            "tax_basis": self.tax_basis,
        }


class StockReading(Observed):
    """Stock of one kind; zero is a stated quantity, never a default for unknown."""

    TABLE: ClassVar[str] = "stock_observations"
    KEY: ClassVar[str] = "stock_id"
    LABEL: ClassVar[str] = "stock"
    offer_kn_id: KnId
    kind: StockKind
    quantity: Count
    expected_on: PartialDate | None = None

    @model_validator(mode="after")
    def _arrival(self) -> Self:
        if self.expected_on is not None and self.kind != "on_order":
            raise ValueError("only stock on order has an expected arrival date")
        return self

    def series_key(self) -> tuple[object, ...]:
        return (self.TABLE, self.offer_kn_id, self.kind)

    def content(self) -> dict[str, Any]:
        return {
            "offer_kn_id": self.offer_kn_id,
            "kind": self.kind,
            "quantity": self.quantity,
            "expected_on": self.expected_on,
        }


class LeadTime(Observed):
    TABLE: ClassVar[str] = "leadtime_observations"
    KEY: ClassVar[str] = "leadtime_id"
    LABEL: ClassVar[str] = "leadtime"
    offer_kn_id: KnId
    factory_days: Count

    def series_key(self) -> tuple[object, ...]:
        return (self.TABLE, self.offer_kn_id)

    def content(self) -> dict[str, Any]:
        return {"offer_kn_id": self.offer_kn_id, "factory_days": self.factory_days}


# Rows that form an offer's time series.
type SeriesRow = PriceBreak | StockReading | LeadTime


class DocumentLink(Observed):
    TABLE: ClassVar[str] = "document_links"
    KEY: ClassVar[str] = "link_id"
    LABEL: ClassVar[str] = "doclink"
    subject_kn_id: KnId
    document_kn_id: KnId

    def content(self) -> dict[str, Any]:
        return {"subject_kn_id": self.subject_kn_id, "document_kn_id": self.document_kn_id}


class MediaReference(Observed):
    """A link and, when fetched under a permitting licence, a hash; never the bytes."""

    TABLE: ClassVar[str] = "media_references"
    KEY: ClassVar[str] = "media_id"
    LABEL: ClassVar[str] = "media"
    subject_kn_id: KnId
    kind: MediaKind
    uri: Text
    sha256: Digest | None = None
    credit: Text | None = None

    def content(self) -> dict[str, Any]:
        return {
            "subject_kn_id": self.subject_kn_id,
            "kind": self.kind,
            "uri": self.uri,
            "sha256": self.sha256,
            "credit": self.credit,
        }


class VendorCategory(Observed):
    TABLE: ClassVar[str] = "vendor_categories"
    KEY: ClassVar[str] = "category_id"
    LABEL: ClassVar[str] = "category"
    subject_kn_id: KnId
    label: Text
    code: Text | None = None

    def content(self) -> dict[str, Any]:
        return {"subject_kn_id": self.subject_kn_id, "label": self.label, "code": self.code}


class SubstituteRelation(Observed):
    """A declared substitute between two distinct parts; it never merges their identities."""

    TABLE: ClassVar[str] = "substitute_relations"
    KEY: ClassVar[str] = "relation_id"
    LABEL: ClassVar[str] = "substitute"
    source_part_kn_id: KnId
    target_part_kn_id: KnId
    declared_by: DeclaredBy
    kind: SubstituteKind

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if self.source_part_kn_id == self.target_part_kn_id:
            raise ValueError("a substitute relates two distinct parts")
        return self

    def content(self) -> dict[str, Any]:
        return {
            "source_part_kn_id": self.source_part_kn_id,
            "target_part_kn_id": self.target_part_kn_id,
            "declared_by": self.declared_by,
            "kind": self.kind,
        }
