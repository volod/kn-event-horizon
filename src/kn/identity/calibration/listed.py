"""Map one InvenTree listing to identity calibration samples."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from kn.contracts.model import canonical
from kn.identity.calibration.model import Sample
from kn.identity.matching.normalizers import normalize
from kn.identity.matching.observe import Key
from kn.identity.model import SourceKey
from kn.interchange.inventree.imports.matched import source_key
from kn.interchange.inventree.imports.scope import (
    ATTACHMENT,
    COMPANY,
    MANUFACTURER_PART,
    SUPPLIER_PART,
    in_scope,
)

Listed = Mapping[str, Mapping[str, Mapping[str, Any]]]
DEFAULT_OBSERVED = "2026-01-01T00:00:00+00:00"


def samples_from_listed(
    source_id: str,
    listed: Listed,
    *,
    observed_at: datetime | None = None,
) -> tuple[Sample, ...]:
    when = observed_at or datetime.fromisoformat(DEFAULT_OBSERVED)
    rows = [
        _company(source_id, key, native, when)
        for key, native in _ordered(listed.get(COMPANY, {}))
        if in_scope(COMPANY, native, listed)
    ]
    makers = {
        key: _company_ref(source_id, native.get("manufacturer"))
        for key, native in listed.get(MANUFACTURER_PART, {}).items()
    }
    for key, native in _ordered(listed.get(MANUFACTURER_PART, {})):
        rows.extend(_part_rows(source_id, key, native, makers.get(key), when))
    for key, native in _ordered(listed.get(SUPPLIER_PART, {})):
        rows.extend(_offer_rows(source_id, key, native, when))
    for key, native in _ordered(listed.get(ATTACHMENT, {})):
        document = _attachment(source_id, key, native, when)
        if document is not None:
            rows.append(document)
    return tuple(rows)


def _ordered(items: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, Mapping[str, Any]]]:
    return sorted(items.items(), key=lambda item: int(item[0]))


def _part_rows(
    source_id: str,
    key: str,
    native: Mapping[str, Any],
    maker: str | None,
    when: datetime,
) -> list[Sample]:
    sample = _part(source_id, key, native, maker, when)
    if sample is None:
        return []
    page = _page(source_id, key, native, when)
    return [sample] if page is None else [sample, page]


def _offer_rows(
    source_id: str, key: str, native: Mapping[str, Any], when: datetime
) -> list[Sample]:
    rows: list[Sample] = []
    offer = _offer(source_id, key, native, when)
    if offer is not None:
        rows.append(offer)
    variant = _variant(source_id, native, when)
    if variant is not None:
        rows.append(variant)
    return rows


def _natural(namespace: str, scope: str | None, value: str) -> Key:
    return Key(namespace=namespace, issuer=scope or namespace, value=canonical([scope, value]))


def _company_ref(source_id: str, pk: object) -> str | None:
    if pk is None:
        return None
    return f"{source_id}:company:{pk}"


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _company(source_id: str, key: str, native: Mapping[str, Any], when: datetime) -> Sample:
    attributes: dict[str, str] = {}
    name = _text(native.get("name"))
    if name is not None:
        attributes["organization.name"] = name
    website = native.get("website")
    domain = normalize("registrable-domain-v1", website) if isinstance(website, str) else None
    if domain is not None:
        attributes["organization.domain"] = domain
    tax_id = _text(native.get("tax_id"))
    keys: tuple[Key, ...] = ()
    if tax_id is not None:
        attributes["organization.tax_id"] = tax_id
        keys = (Key(namespace="organization.tax_id", issuer="undetermined", value=tax_id),)
    return Sample(
        entity_class="core.organization",
        record=source_key(source_id, COMPANY, key),
        version="1",
        observed_at=when,
        attributes=attributes,
        authoritative=keys,
    )


def _part(
    source_id: str,
    key: str,
    native: Mapping[str, Any],
    maker: str | None,
    when: datetime,
) -> Sample | None:
    mpn = _text(native.get("MPN"))
    if maker is None or mpn is None:
        return None
    normalized = normalize("mpn-v1", mpn)
    if normalized is None:
        return None
    return Sample(
        entity_class="core.manufacturer_part",
        record=source_key(source_id, MANUFACTURER_PART, key),
        version="1",
        observed_at=when,
        attributes={"part.manufacturer": maker, "part.mpn": mpn},
        authoritative=(_natural("part.mpn", maker, normalized),),
    )


def _offer(source_id: str, key: str, native: Mapping[str, Any], when: datetime) -> Sample | None:
    supplier = _company_ref(source_id, native.get("supplier"))
    sku = _text(native.get("SKU"))
    if supplier is None or sku is None:
        return None
    normalized = normalize("identifier-v1", sku)
    if normalized is None:
        return None
    return Sample(
        entity_class="core.supplier_offer",
        record=source_key(source_id, SUPPLIER_PART, key),
        version="1",
        observed_at=when,
        attributes={"offer.supplier": supplier, "offer.sku": sku},
        authoritative=(_natural("offer.sku", supplier, normalized),),
    )


def _variant(source_id: str, native: Mapping[str, Any], when: datetime) -> Sample | None:
    manufacturer_part = native.get("manufacturer_part")
    if manufacturer_part is None:
        return None
    part_key = str(manufacturer_part)
    packaging = native.get("packaging")
    folded = normalize("casefold-v1", packaging) if isinstance(packaging, str) else None
    part_ref = f"{source_id}:manufacturer_part:{part_key}"
    record = source_key(source_id, MANUFACTURER_PART, part_key, f"/variant:{folded or ''}")
    return Sample(
        entity_class="core.orderable_variant",
        record=record,
        version="1",
        observed_at=when,
        attributes={
            "variant.part": part_ref,
            **({"variant.packaging": folded} if folded else {}),
        },
        authoritative=(_natural("variant.packaging", part_ref, folded or ""),),
    )


def _page(source_id: str, key: str, native: Mapping[str, Any], when: datetime) -> Sample | None:
    return _document(source_key(source_id, MANUFACTURER_PART, key, "/link"), native, when)


def _attachment(
    source_id: str, key: str, native: Mapping[str, Any], when: datetime
) -> Sample | None:
    return _document(source_key(source_id, ATTACHMENT, key), native, when)


def _document(record: SourceKey, native: Mapping[str, Any], when: datetime) -> Sample | None:
    uri = _text(native.get("link"))
    if uri is None:
        return None
    normalized = normalize("identifier-v1", uri)
    if normalized is None:
        return None
    return Sample(
        entity_class="core.document_reference",
        record=record,
        version="1",
        observed_at=when,
        attributes={"document.uri": uri},
        authoritative=(_natural("document.uri", None, normalized),),
    )
