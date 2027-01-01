"""Match every listed object in dependency order: companies, parts, offers, then documents."""

from collections.abc import Iterator

from kn.archive.model import Metadata
from kn.identity.matching.normalizers import normalize
from kn.identity.model import SourceKey
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.binding_key import stated_kn_id
from kn.interchange.inventree.imports.identify import (
    BINDING_CONFLICT,
    Claimant,
    NaturalKey,
    Resolved,
    Resolver,
)
from kn.interchange.inventree.imports.ledger import Bound
from kn.interchange.inventree.imports.matched import Matched, delivered, source_key
from kn.interchange.inventree.imports.pages import ObjectKey
from kn.interchange.inventree.imports.report import INFORMATIONAL, ImportReport
from kn.interchange.inventree.imports.scope import (
    ATTACHMENT,
    COMPANY,
    MANUFACTURER_PART,
    PART,
    SUPPLIER_PART,
    in_scope,
)

ORGANIZATION_CLASS = "core.organization"
PART_CLASS = "core.manufacturer_part"
VARIANT_CLASS = "core.orderable_variant"
OFFER_CLASS = "core.supplier_offer"
DOCUMENT_CLASS = "core.document_reference"
# Whatever other classes its object has, a listed item states the one of its resource.
RESOURCE_CLASSES = {
    COMPANY: ORGANIZATION_CLASS,
    MANUFACTURER_PART: PART_CLASS,
    PART: PART_CLASS,
    SUPPLIER_PART: OFFER_CLASS,
}
METADATA_CONFLICT = "metadata_conflict"
REFERENCE = "reference_unresolved"
# The replayed import had left the object out.
LEFT_OUT = "left_out"


class Matcher:
    def __init__(
        self, collected: Collected, resolver: Resolver, report: ImportReport, *, settled: bool
    ) -> None:
        self.collected = collected
        self.resolver = resolver
        self.report = report
        # A replay of an import that reached its end repeats exactly the objects it loaded.
        self.settled = settled
        self.source_id = collected.key.source_id
        self.result = Matched()
        self.listed = {
            name: {key: item.native for key, item in items.items()}
            for name, items in collected.items.items()
        }

    def run(self) -> Matched:
        for item in self._items(COMPANY):
            self._company(item)
        for item in self._items(MANUFACTURER_PART):
            self._manufacturer_part(item)
        for item in self._items(PART):
            self._part(item)
        for item in self._items(SUPPLIER_PART):
            self._supplier_part(item)
        for item in self._items(ATTACHMENT):
            self._attachment(item)
        return self.result

    def _items(self, resource: str) -> Iterator[Item]:
        items = self.collected.items.get(resource, {})
        yield from (items[key] for key in sorted(items, key=int))

    def _company(self, item: Item) -> None:
        if not in_scope(COMPANY, item.native, self.listed):
            self._skip(item, "customer_only")
            return
        attributes = _stated(
            {"organization.name": item.native.get("name")}
            | {"organization.domain": _domain(item.native.get("website"))}
        )
        self._match(item, ORGANIZATION_CLASS, attributes)

    def _manufacturer_part(self, item: Item) -> None:
        maker = self.reference(item, "manufacturer", COMPANY)
        if maker is None:
            self._skip(item, REFERENCE)
            return
        natural = self._part_key(item, maker)
        if natural is None:
            self._skip(item, "mpn_missing")
            return
        attributes = {"part.manufacturer": maker, "part.mpn": item.native["MPN"]}
        if self._match(item, PART_CLASS, _stated(attributes), natural) is not None:
            self._page(item)

    def _part_key(self, item: Item, maker: str) -> NaturalKey | None:
        mpn = item.native.get("MPN")
        return self._natural(PART_CLASS, "part.manufacturer", maker, "part.mpn", mpn)

    def _part(self, item: Item) -> None:
        """An internal part stands for the one manufacturer part that it has.

        A copy that carries a KN ID in its metadata is a conflict even when it has no
        manufacturer part of its own."""
        if self._copied(item, PART_CLASS):
            return
        makes = [
            other
            for other in self.collected.items.get(MANUFACTURER_PART, {}).values()
            if other.native.get("part") == item.native["pk"]
        ]
        found = [self.result.objects.get((MANUFACTURER_PART, other.key)) for other in makes]
        owners = {other.kn_id for other in found if other is not None}
        if not makes:
            self._skip(item, "internal_part_only")
        elif None in found:
            self._skip(item, REFERENCE)
        elif len(owners) > 1:
            self._skip(item, "several_manufacturer_parts")
        else:
            linked = self.resolver.owner(source_key(self.source_id, PART, item.key))
            if linked is not None and linked not in owners:
                self._skip(item, BINDING_CONFLICT)
                return
            maker = self.reference(makes[0], "manufacturer", COMPANY)
            assert maker is not None
            # Its identity is that of its manufacturer part, so it states no attribute itself.
            self._match(item, PART_CLASS, {}, self._part_key(makes[0], maker))

    def _supplier_part(self, item: Item) -> None:
        supplier = self.reference(item, "supplier", COMPANY)
        sku = item.native.get("SKU")
        if supplier is None:
            self._skip(item, REFERENCE)
            return
        natural = self._natural(OFFER_CLASS, "offer.supplier", supplier, "offer.sku", sku)
        if natural is None:
            self._skip(item, "sku_missing")
            return
        # The variant is a claim and no identity attribute: KN derives it from the packaging text,
        # and an edit of that text does not make another offer.
        variant = self._variant(item)
        if variant is not None:
            self.result.variants[item.key] = variant
        attributes = {"offer.supplier": supplier, "offer.sku": sku}
        self._match(item, OFFER_CLASS, _stated(attributes), natural)

    def _variant(self, item: Item) -> Resolved | None:
        """InvenTree has no orderable variant: it is the manufacturer part in this packaging."""
        if item.native.get("manufacturer_part") is None:
            return None
        part = self.reference(item, "manufacturer_part", MANUFACTURER_PART)
        if part is None:
            self.report.ignore(item.resource, item.key, "manufacturer_part", REFERENCE)
            return None
        stated = item.native.get("packaging")
        packaging = normalize("casefold-v1", stated) if isinstance(stated, str) else None
        record = source_key(
            self.source_id,
            MANUFACTURER_PART,
            str(item.native["manufacturer_part"]),
            f"/variant:{packaging or ''}",
        )
        first = self.result.variant_items.setdefault(record.key, item)
        claimant = Claimant(
            resource=MANUFACTURER_PART,
            key=record.key,
            record=record,
            class_id=VARIANT_CLASS,
            attributes=_stated({"variant.part": part, "variant.packaging": packaging}),
            capture=first.capture,
            natural=NaturalKey(
                "variant.packaging",
                "variant.part",
                part,
                "variant.packaging",
                packaging or "",
            ),
        )
        if self._left_out(record, first.capture):
            self.report.ignore(item.resource, item.key, "manufacturer_part", LEFT_OUT)
            return None
        found = self.resolver.resolve(claimant)
        if isinstance(found, str):
            self.report.ignore(item.resource, item.key, "manufacturer_part", found)
            return None
        return found

    def _page(self, item: Item) -> None:
        """The link of a manufacturer part is a product page, a document of its own."""
        uri = item.native.get("link")
        natural = self._natural(DOCUMENT_CLASS, None, None, "document.uri", uri)
        record = source_key(self.source_id, MANUFACTURER_PART, item.key, "/link")
        if natural is None:
            return
        if self._left_out(record, item.capture):
            self.report.ignore(item.resource, item.key, "link", LEFT_OUT)
            return
        claimant = Claimant(
            MANUFACTURER_PART,
            record.key,
            record,
            DOCUMENT_CLASS,
            _stated({"document.uri": uri}),
            item.capture,
            natural,
        )
        found = self.resolver.resolve(claimant)
        if isinstance(found, str):
            self.report.ignore(item.resource, item.key, "link", found)
        else:
            self.result.pages[item.key] = found

    def _attachment(self, item: Item) -> None:
        uri = item.native.get("link")
        natural = self._natural(DOCUMENT_CLASS, None, None, "document.uri", uri)
        if natural is None:
            self._skip(item, "uploaded_file")
            return
        subject = self.subject(item)
        if isinstance(subject, str):
            self._skip(item, subject)
            return
        self._match(item, DOCUMENT_CLASS, _stated({"document.uri": uri}), natural)

    def subject(self, item: Item) -> tuple[str, Resolved] | str:
        """The matched object that a price, a parameter or a document belongs to, or why not."""
        key = self.named(item)
        if key is None:
            return "subject_not_exchanged"
        found = self.loaded(key, item)
        if found is not None:
            return key[0], found
        outside = self.result.reasons.get(key) in INFORMATIONAL
        return "subject_not_exchanged" if outside else "subject_unresolved"

    def named(self, item: Item) -> ObjectKey | None:
        """The object that an item names as its subject, or none for a type that KN does not map."""
        mapping = self.collected.adapter.resource(item.resource)
        assert mapping is not None and mapping.subject is not None
        subject = mapping.subject
        resource = subject.resource
        if subject.type_native is not None:
            stated = item.native.get(subject.type_native)
            resource = next((k for k, value in subject.types.items() if value == stated), None)
        return None if resource is None else (resource, str(item.native.get(subject.native)))

    def loaded(self, key: ObjectKey, item: Item) -> Resolved | None:
        """The object of this import, or one that it does not list. `item` belongs to it."""
        return self.result.objects.get(key) or self._unlisted(key, item)

    def reference(self, item: Item, native: str, resource: str) -> str | None:
        """The KN ID of the object that a field of this item names."""
        key = (resource, str(item.native.get(native)))
        found = self.result.objects.get(key)
        return self._linked(key) if found is None else found.kn_id

    def _linked(self, key: ObjectKey) -> str | None:
        """The KN ID of an object that this import does not hold, from its recorded link.

        An update cursor leaves out what did not change, and a withdrawn page is not readable. An
        object that the import holds and left out stays unresolved.
        """
        if key[1] in self.collected.items.get(key[0], {}) or key in self.collected.missing:
            return None
        return self.resolver.owner(source_key(self.source_id, *key))

    def _unlisted(self, key: ObjectKey, item: Item) -> Resolved | None:
        """The same for an object that this item belongs to, whose link the item's claims use."""
        if key in self.result.unlisted:
            return self.result.unlisted[key]
        if self._linked(key) is None:
            return None
        record = source_key(self.source_id, *key)
        class_id = RESOURCE_CLASSES[key[0]]
        found = self.resolver.resolve(Claimant(*key, record, class_id, {}, item.capture))
        if isinstance(found, str):
            return None
        self.result.unlisted[key] = found
        return found

    def _natural(
        self,
        class_id: str,
        scope_field: str | None,
        scope: str | None,
        field_id: str,
        value: object,
    ) -> NaturalKey | None:
        if not isinstance(value, str):
            return None
        profile = self.resolver.profiles[class_id]
        normalizer = next(a.normalizer for a in profile.attributes if a.field_id == field_id)
        normalized = normalize(normalizer, value)
        if normalized is None:
            return None
        return NaturalKey(field_id, scope_field, scope, field_id, normalized)

    def _match(
        self,
        item: Item,
        class_id: str,
        attributes: dict[str, str],
        natural: NaturalKey | None = None,
    ) -> Resolved | None:
        key = (item.resource, item.key)
        record = source_key(self.source_id, *key)
        if self._left_out(record, item.capture):
            self._skip(item, LEFT_OUT)
            return None
        if self._copied(item, class_id):
            return None
        found = self.resolver.resolve(
            Claimant(*key, record, class_id, attributes, item.capture, natural)
        )
        if isinstance(found, str):
            self._skip(item, found)
            return None
        self.result.objects[key] = found
        return found

    def _copied(self, item: Item, class_id: str) -> bool:
        """An object whose metadata names a KN ID that no binding of it proves: a copy, left out."""
        key = (item.resource, item.key)
        claimed = stated_kn_id(self.collected.metadata.get(key, {}))
        ledger = self.resolver.ledger
        if claimed is None or key in ledger.active or key in ledger.waiting or self.settled:
            return False
        self._skip(item, METADATA_CONFLICT)
        record = source_key(self.source_id, *key)
        self.result.copies.append(
            Bound(item.resource, class_id, item.key, claimed, record, item.capture)
        )
        return True

    def _left_out(self, record: SourceKey, capture: Metadata) -> bool:
        return self.settled and delivered(self.resolver.state(), record, capture) is None

    def _skip(self, item: Item, reason: str) -> None:
        self.result.reasons[item.resource, item.key] = reason
        self.report.skip(item.resource, item.key, reason)


def _stated(values: dict[str, object]) -> dict[str, str]:
    return {name: value for name, value in values.items() if isinstance(value, str) and value}


def _domain(website: object) -> str | None:
    return normalize("registrable-domain-v1", website) if isinstance(website, str) else None
