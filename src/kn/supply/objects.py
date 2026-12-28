"""Typed rows of the supply object tables: the current selected facts of each KN object.

A row reflects the canonical facts selected for one object; `fact_digest` names those fact
versions and `projected_at` their knowledge time. Identity keys follow the match profiles: a
manufacturer part is its legal manufacturer plus its exact MPN, so one MPN from two manufacturers
is two parts. Packaging variants of a part are orderable variants, and supplier offers point at a
variant, so counting parts through offers counts each part once.
"""

from collections.abc import Iterable
from typing import Any, ClassVar, Literal, Self

from pydantic import model_validator

from kn.identity.matching.normalizers import mpn
from kn.identity.model import KnId
from kn.keys.registry import Digest
from kn.review.model import Frozen, Instant, Text, digest
from kn.supply.rows import Amount, Count, Country, Language, PartialDate, PositiveCount

type Role = Literal[
    "manufacturer", "brand_owner", "distributor", "authorized_reseller", "contract_manufacturer"
]
type Msl = Literal["1", "2", "2a", "3", "4", "5", "5a", "6"]
type DocumentKind = Literal[
    "datasheet",
    "errata",
    "application_note",
    "reference_manual",
    "user_manual",
    "pcn",
    "pdn",
    "cad_symbol",
    "footprint",
    "model_3d",
    "compliance_declaration",
    "certificate",
    "handling_instructions",
    "product_page",
    "flyer",
    "other",
]
type NoticeKind = Literal["pcn", "pdn", "eol"]
LINEAGE = frozenset({"projected_at", "fact_digest"})


def fact_digest(fact_version_ids: Iterable[str]) -> str:
    """The digest a projection row records over the canonical fact versions it reflects."""
    return digest(sorted(set(fact_version_ids)))


class Projected(Frozen):
    """One row of a supply object table; column names equal the model's field names."""

    TABLE: ClassVar[str]
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id",)
    kn_id: KnId
    projected_at: Instant
    fact_digest: Digest

    def row(self) -> dict[str, Any]:
        return self.model_dump()


class Organization(Projected):
    TABLE: ClassVar[str] = "organizations"
    name: Text | None = None
    lei: Text | None = None
    website: Text | None = None
    domain: Text | None = None
    country: Country | None = None


class OrganizationRole(Projected):
    TABLE: ClassVar[str] = "organization_roles"
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id", "role")
    role: Role


class OrganizationBrand(Projected):
    TABLE: ClassVar[str] = "organization_brands"
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id", "brand")
    brand: Text


class OrganizationAlias(Projected):
    TABLE: ClassVar[str] = "organization_aliases"
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id", "alias")
    alias: Text


class OrganizationTaxId(Projected):
    TABLE: ClassVar[str] = "organization_tax_ids"
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id", "jurisdiction", "tax_id")
    jurisdiction: Country
    tax_id: Text


class ProductFamily(Projected):
    TABLE: ClassVar[str] = "product_families"
    manufacturer_kn_id: KnId
    name: Text


class ProductModel(Projected):
    TABLE: ClassVar[str] = "product_models"
    manufacturer_kn_id: KnId
    family_kn_id: KnId | None = None
    name: Text


class ManufacturerPart(Projected):
    """A legal manufacturer plus an exact MPN; quantities are in the registry's normalized units."""

    TABLE: ClassVar[str] = "manufacturer_parts"
    manufacturer_kn_id: KnId
    mpn: Text
    model_kn_id: KnId | None = None
    series: Text | None = None
    revision: Text | None = None
    package_code: Text | None = None
    packaging_suffix: Text | None = None
    gtin: Text | None = None
    description_short: Text | None = None
    description_long: Text | None = None
    description_language: Language | None = None
    keywords: Text | None = None
    vendor_updated_at: Instant | None = None
    package_type: Text | None = None
    pin_count: PositiveCount | None = None
    length: Amount | None = None
    width: Amount | None = None
    height: Amount | None = None
    weight: Amount | None = None
    msl: Msl | None = None
    peak_reflow_temp: Amount | None = None
    peak_reflow_time: Amount | None = None

    @property
    def identity(self) -> tuple[str, str]:
        """The identity key: legal manufacturer and the mpn-v1 normalized MPN."""
        return self.manufacturer_kn_id, mpn(self.mpn)

    def row(self) -> dict[str, Any]:
        return {**super().row(), "mpn_normalized": mpn(self.mpn)}


class PartAlias(Projected):
    TABLE: ClassVar[str] = "part_aliases"
    KEYS: ClassVar[tuple[str, ...]] = ("kn_id", "alias")
    alias: Text


class OrderableVariant(Projected):
    TABLE: ClassVar[str] = "orderable_variants"
    part_kn_id: KnId
    ordering_suffix: Text | None = None
    manufacturer_code: Text | None = None
    gtin: Text | None = None
    packaging: Text | None = None
    standard_pack_quantity: PositiveCount | None = None
    minimum_order_quantity: PositiveCount | None = None
    order_multiple: PositiveCount | None = None


class SupplierOffer(Projected):
    TABLE: ClassVar[str] = "supplier_offers"
    supplier_kn_id: KnId
    sku: Text
    variant_kn_id: KnId
    packaging: Text | None = None
    pack_quantity: PositiveCount | None = None
    minimum_order_quantity: PositiveCount | None = None
    order_multiple: PositiveCount | None = None
    maximum_order_quantity: Count | None = None
    ship_from_region: Text | None = None
    authorized: bool | None = None
    product_uri: Text | None = None


class DocumentReference(Projected):
    """A link-and-hash document; a notice carries its identifier and kind together."""

    TABLE: ClassVar[str] = "document_references"
    kind: DocumentKind
    uri: Text
    title: Text | None = None
    number: Text | None = None
    revision: Text | None = None
    published_on: PartialDate | None = None
    sha256: Digest | None = None
    rights: Text | None = None
    notice_id: Text | None = None
    notice_kind: NoticeKind | None = None
    notice_published_on: PartialDate | None = None
    notice_effective_on: PartialDate | None = None

    @model_validator(mode="after")
    def _notice(self) -> Self:
        if (self.notice_id is None) != (self.notice_kind is None):
            raise ValueError("a notice states its identifier and its kind together")
        return self


def parts_offered(
    offers: Iterable[SupplierOffer], variants: Iterable[OrderableVariant]
) -> frozenset[str]:
    """The distinct manufacturer parts behind offers; packaging variants count once."""
    part_of = {variant.kn_id: variant.part_kn_id for variant in variants}
    return frozenset(part_of[offer.variant_kn_id] for offer in offers)
