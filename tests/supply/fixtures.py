"""Synthetic supply rows: one of every table and the specification's identity scenarios.

The values are fixtures, never facts (rule 9). KN IDs are fixed UUIDv7 strings so keys, snapshots
and expected rows stay deterministic.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from kn.review.model import digest
from kn.supply.declarations import (
    ComplianceDeclaration,
    LifecycleDeclaration,
    OrganizationControl,
    TradeDeclaration,
)
from kn.supply.dictionary import Dictionary, load_dictionary
from kn.supply.objects import (
    DocumentReference,
    ManufacturerPart,
    OrderableVariant,
    Organization,
    OrganizationAlias,
    OrganizationBrand,
    OrganizationTaxId,
    PartAlias,
    ProductFamily,
    ProductModel,
    SupplierOffer,
    fact_digest,
)
from kn.supply.observations import (
    DocumentLink,
    LeadTime,
    MediaReference,
    PriceBreak,
    StockReading,
    SubstituteRelation,
    VendorCategory,
)
from kn.supply.parameters import Reading, observe
from kn.supply.rows import Observed, Provenance
from kn.supply.store import SupplyRow
from tests.sample_keys import sample_key

ROOT = Path(__file__).resolve().parents[2]
T0 = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
MAKER = "kn:0193a6f8-0000-7000-8000-000000000001"
OTHER_MAKER = "kn:0193a6f8-0000-7000-8000-000000000002"
DISTRIBUTOR = "kn:0193a6f8-0000-7000-8000-000000000003"
PARENT = "kn:0193a6f8-0000-7000-8000-000000000004"
FAMILY = "kn:0193a6f8-0000-7000-8000-000000000010"
MODEL = "kn:0193a6f8-0000-7000-8000-000000000011"
PART = "kn:0193a6f8-0000-7000-8000-000000000020"
OTHER_PART = "kn:0193a6f8-0000-7000-8000-000000000021"
REEL = "kn:0193a6f8-0000-7000-8000-000000000030"
TRAY = "kn:0193a6f8-0000-7000-8000-000000000031"
REEL_OFFER = "kn:0193a6f8-0000-7000-8000-000000000040"
TRAY_OFFER = "kn:0193a6f8-0000-7000-8000-000000000041"
DATASHEET = "kn:0193a6f8-0000-7000-8000-000000000050"
NOTICE = "kn:0193a6f8-0000-7000-8000-000000000051"
DISTRIBUTOR_SOURCE = "microelectronics:C01"
MAKER_SOURCE = "microelectronics:V17"
DIGEST = fact_digest(["fact-version-1"])


def provenance(
    source: str = MAKER_SOURCE,
    version: str = "source-version-1",
    at: datetime = T0,
    assertion: str = "declared",
) -> Provenance:
    return Provenance.model_validate(
        {
            "source_id": source,
            "source_version_id": digest(version),
            "evidence_id": sample_key("evidence", version),
            "assertion_type": assertion,
            "observed_at": at,
            "recorded_at": at + timedelta(minutes=5),
        }
    )


def lineage() -> dict[str, object]:
    return {"projected_at": T0 + timedelta(hours=1), "fact_digest": DIGEST}


def part(kn_id: str = PART, manufacturer: str = MAKER, mpn: str = "BMI270") -> ManufacturerPart:
    return ManufacturerPart(
        kn_id=kn_id,
        manufacturer_kn_id=manufacturer,
        mpn=mpn,
        model_kn_id=MODEL,
        series="BMI2",
        package_code="LGA-14",
        description_short="6-axis IMU",
        description_language="en",
        package_type="LGA",
        pin_count=14,
        length=Decimal("0.0025"),
        width=Decimal("0.003"),
        height=Decimal("0.00083"),
        weight=Decimal("0.00001"),
        msl="1",
        peak_reflow_temp=Decimal("533.15"),
        peak_reflow_time=Decimal(30),
        **lineage(),
    )


def packaging_variants() -> tuple[OrderableVariant, OrderableVariant]:
    return (
        OrderableVariant(
            kn_id=REEL,
            part_kn_id=PART,
            ordering_suffix="TR",
            packaging="tape and reel",
            **lineage(),
        ),
        OrderableVariant(
            kn_id=TRAY, part_kn_id=PART, ordering_suffix="TY", packaging="tray", **lineage()
        ),
    )


def offers() -> tuple[SupplierOffer, SupplierOffer]:
    common = {"supplier_kn_id": DISTRIBUTOR, "authorized": True, **lineage()}
    return (
        SupplierOffer(kn_id=REEL_OFFER, sku="828-BMI270TR-ND", variant_kn_id=REEL, **common),
        SupplierOffer(kn_id=TRAY_OFFER, sku="828-BMI270TY-ND", variant_kn_id=TRAY, **common),
    )


def price(quantity: int = 1, amount: str = "4.21", at: datetime = T0) -> PriceBreak:
    return PriceBreak(
        **provenance(DISTRIBUTOR_SOURCE, f"price-{quantity}-{at.isoformat()}", at).model_dump(),
        offer_kn_id=REEL_OFFER,
        quantity=quantity,
        unit_price=Decimal(amount),
        currency="EUR",
        customer_class="list",
        tax_basis="tax excluded",
    )


def stock(quantity: int, at: datetime, kind: str = "on_hand") -> StockReading:
    return StockReading(
        **provenance(DISTRIBUTOR_SOURCE, f"stock-{at.isoformat()}", at).model_dump(),
        offer_kn_id=REEL_OFFER,
        kind=kind,
        quantity=quantity,
    )


def parameter(dictionary: Dictionary) -> Observed:
    reading = Reading(
        field_id="param.supply_v_min_max",
        raw_value="1.71 V ... 3.6 V",
        qualifier="recommended_operating",
        unit="mV",
        minimum=Decimal(1710),
        maximum=Decimal(3600),
        conditions={"rail": "VDD", "limit_kind": "operating"},
        native_name="Supply voltage",
    )
    return observe(dictionary, PART, reading, provenance())


def missing_parameter(dictionary: Dictionary) -> Observed:
    """A value that the source leaves out, for one version of the product."""
    reading = Reading(
        field_id="param.energy.active_current",
        missing_reason="not_disclosed",
        qualifier="declared",
        subject_version="Rev B",
        native_name="Active current",
    )
    return observe(dictionary, MODEL, reading, provenance())


def objects() -> list[SupplyRow]:
    return [
        Organization(kn_id=MAKER, name="Example Sensortec GmbH", country="DE", **lineage()),
        Organization(kn_id=DISTRIBUTOR, name="Example Distribution Inc.", **lineage()),
        OrganizationBrand(kn_id=MAKER, brand="Example Sensors", **lineage()),
        OrganizationAlias(kn_id=MAKER, alias="Example Sensortec", **lineage()),
        OrganizationTaxId(kn_id=MAKER, jurisdiction="DE", tax_id="DE000000000", **lineage()),
        ProductFamily(kn_id=FAMILY, manufacturer_kn_id=MAKER, name="BMI2", **lineage()),
        ProductModel(
            kn_id=MODEL, manufacturer_kn_id=MAKER, family_kn_id=FAMILY, name="BMI270", **lineage()
        ),
        part(),
        PartAlias(kn_id=PART, alias="BMI 270", **lineage()),
        *packaging_variants(),
        *offers(),
        DocumentReference(
            kn_id=DATASHEET,
            kind="datasheet",
            uri="https://example.invalid/bmi270.pdf",
            number="DS-0001",
            revision="1.6",
            published_on="2026-03",
            **lineage(),
        ),
        DocumentReference(
            kn_id=NOTICE,
            kind="pcn",
            uri="https://example.invalid/pcn-1.pdf",
            notice_id="PCN-1",
            notice_kind="pcn",
            notice_published_on="2026-11-02",
            **lineage(),
        ),
    ]


def observations(dictionary: Dictionary) -> list[SupplyRow]:
    source = provenance().model_dump()
    return [
        price(),
        stock(1200, T0),
        LeadTime(
            **provenance(DISTRIBUTOR_SOURCE).model_dump(), offer_kn_id=REEL_OFFER, factory_days=84
        ),
        LifecycleDeclaration(
            **source,
            subject_kn_id=PART,
            status="active",
            longevity_end_date="2036",
            notice_kn_id=NOTICE,
        ),
        ComplianceDeclaration(
            **source,
            subject_kn_id=PART,
            jurisdiction="EU",
            rohs_status="compliant",
            rohs_directive="2011/65/EU with 2015/863",
        ),
        TradeDeclaration(**source, subject_kn_id=REEL, jurisdiction="US", tariff_code="8542.39"),
        OrganizationControl(
            **source, subject_kn_id=MAKER, parent_kn_id=PARENT, control_type="direct_parent"
        ),
        parameter(dictionary),
        missing_parameter(dictionary),
        DocumentLink(**source, subject_kn_id=PART, document_kn_id=DATASHEET),
        MediaReference(
            **source, subject_kn_id=PART, kind="image", uri="https://example.invalid/bmi270.png"
        ),
        VendorCategory(
            **provenance(DISTRIBUTOR_SOURCE).model_dump(),
            subject_kn_id=PART,
            label="Motion Sensors - IMUs",
            code="785",
        ),
        SubstituteRelation(
            **source,
            source_part_kn_id=PART,
            target_part_kn_id=OTHER_PART,
            declared_by="manufacturer",
            kind="functional_equivalent",
        ),
    ]


def one_of_each() -> list[SupplyRow]:
    """One consistent row of every supply table; parts referenced by relations exist."""
    other = part(OTHER_PART, MAKER, "BMI323")
    return [*objects(), other, *observations(load_dictionary(ROOT))]
