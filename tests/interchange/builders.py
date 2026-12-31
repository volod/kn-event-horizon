"""Synthetic interchange documents. Committed fixtures are their canonical JSON."""

import hashlib
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.identity.model import Candidate, Match, MatchTrace, SourceKey
from kn.interchange.export.classes import object_classes
from kn.interchange.export.evidenced import Cited, Stated
from kn.interchange.export.identity_origins import Origin
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.query import assemble
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS, InterchangeContract
from kn.quality.project_root import discover_project_root
from tests.sample_keys import sample_key

ORG = "kn:019b76da-a800-7000-8000-0000000000a1"
FAMILY = "kn:019b76da-a800-7000-8000-0000000000a2"
MODEL = "kn:019b76da-a800-7000-8000-0000000000a3"
PART = "kn:019b76da-a800-7000-8000-0000000000a4"
OTHER_PART = "kn:019b76da-a800-7000-8000-0000000000a5"
DOCUMENT = "kn:019b76da-a800-7000-8000-0000000000a6"
SUCCESSOR = "kn:019b76da-a800-7000-8000-0000000000a9"
SPLIT_LEFT = "kn:019b76da-a800-7000-8000-0000000000b2"
SPLIT_RIGHT = "kn:019b76da-a800-7000-8000-0000000000b3"
SUPPLIER = "kn:019b76da-a800-7000-8000-0000000000c1"
OFFER = "kn:019b76da-a800-7000-8000-0000000000c2"
VARIANT = "kn:019b76da-a800-7000-8000-0000000000d1"

DIGEST = "a" * 64
CLAIM = sample_key("claim", "fixture")
FETCHED = "2026-01-15T12:00:00Z"
_MISSING = object()


def held(class_id: str, valid_to: str | None = None) -> dict[str, str | None]:
    """A class of an object with its validity."""
    return {"class": class_id, "valid_from": "2026-01-01T00:00:00Z", "valid_to": valid_to}


def evident(
    value: Mapping[str, Any],
    rights: str = "CC0-1.0",
    source_id: str = "fixture",
    claim: str = CLAIM,
) -> Stated:
    """An identity attribute or an identifier with one claim behind it."""
    return Stated(dict(value), (Cited(claim, rights, source_id),))


def identity(
    contract: InterchangeContract, class_id: str, rights: str = "CC0-1.0", **values: str
) -> tuple[Stated, ...]:
    """The attributes of one complete key: `values` by the last part of the field ID."""
    keys = contract.classes_by_id[class_id].blocking_keys
    short = {field_id: field_id.rpartition(".")[2] for key in keys for field_id in key}
    key = next(
        (key for key in keys if values and {short[name] for name in key} <= set(values)), None
    )
    objects = {"manufacturer", "supplier", "part"}
    return tuple(
        evident(
            attribute(
                contract,
                class_id,
                field_id,
                values.get(short[field_id], ORG if short[field_id] in objects else "Fixture"),
            ),
            rights,
        )
        for field_id in key or keys[-1]
    )


def named_object(contract: InterchangeContract, kn_id: str, class_id: str) -> ObjectSnapshot:
    """An object that states nothing except its identity attributes."""
    return ObjectSnapshot(
        kn_id,
        class_id,
        "active",
        attributes=identity(contract, class_id),
        classes=(held(class_id),),
    )


def matched(record: SourceKey, kn_id: str) -> Match:
    """The match that a source record had before its next event, which belongs to it."""
    trace = MatchTrace(
        request_digest=DIGEST,
        source_version="1",
        route="existing_link",
        prior=0.5,
        followup_count=1,
    )
    return Match(
        record=record,
        profile_digest=DIGEST,
        profile_version="1.0.0",
        candidates=(Candidate(kn_id=kn_id, features=(), score=0, probability=0.5),),
        decision="link",
        selected=kn_id,
        trace=trace,
    )


def all_evident(wanted: Collection[Origin]) -> dict[Origin, Cited]:
    """Some claim stands behind every statement of the journal."""
    return {origin: Cited(CLAIM, "CC0-1.0", "fixture") for origin in wanted}


def assemble_rows(
    tables: Mapping[str, Any], readings: Sequence[tuple[str, Reading]] = (), *, as_of: str
) -> Snapshot:
    """The snapshot of the rows that the identity journal projects."""
    events = tables["lifecycle_events"]
    return assemble(
        load(discover_project_root()),
        tables["objects"],
        object_classes(
            tables["object_classes"], {str(row["event_id"]): str(row["kind"]) for row in events}
        ),
        tables["redirects"],
        tables["identifiers"],
        tables["attributes"],
        events,
        readings,
        as_of=as_of,
        evidence=all_evident,
    )


def examples(contract: InterchangeContract) -> dict[str, tuple[str, dict[str, Any]]]:
    """One document per supply class, plus package manifests and loss reports."""
    records = _records(contract)
    loss = _loss()
    empty_loss = _loss(items=[])
    full = _manifest(contract, records, loss, kind="full", watermark=None)
    delta = _manifest(
        contract,
        {"object-manufacturer-part.json": records["object-manufacturer-part.json"]},
        loss,
        kind="delta",
        watermark="2026-01-01T00:00:00Z",
    )
    empty = _manifest(contract, {}, empty_loss, kind="full", watermark=None)
    return {
        **records,
        "manifest-full.json": ("package_manifest", full),
        "manifest-delta.json": ("package_manifest", delta),
        "manifest-empty.json": ("package_manifest", empty),
        "loss-report.json": ("loss_report", loss),
        "loss-report-empty.json": ("loss_report", empty_loss),
    }


def attribute(
    contract: InterchangeContract,
    class_id: str,
    field_id: str,
    original: str,
    normalized: str | None = None,
) -> dict[str, str]:
    """An identity attribute using the class profile's normalizer."""
    declared = contract.classes_by_id[class_id].attributes
    normalizer = next(item.normalizer for item in declared if item.field_id == field_id)
    return {
        "field_id": field_id,
        "normalizer": normalizer,
        "original": original,
        "normalized": original if normalized is None else normalized,
    }


def provenance() -> dict[str, str]:
    return {
        "claim_key": CLAIM,
        "producer_instance_id": "other-instance",
        "fetched_at": FETCHED,
        "licence": "CC0-1.0",
        "origin_uri": "https://example.invalid/parts/lm358",
        "record_version": "1",
    }


def stated(field_id: str, change: str, **extra: Any) -> dict[str, Any]:
    """A stated field. Pass `value` even when it is false or zero."""
    item: dict[str, Any] = {"change": change, "field_id": field_id, "provenance": provenance()}
    if "value" in extra:
        item["value"] = extra.pop("value")
    item.update(extra)
    return item


def emptied(field_id: str) -> dict[str, Any]:
    return {
        "change": "emptied",
        "field_id": field_id,
        "missing_reason": "source_empty",
        "provenance": provenance(),
    }


def not_stated(field_id: str) -> dict[str, Any]:
    return {"change": "not_stated", "field_id": field_id}


def stamp(scope: str, *, field_id: str | None = None, attribution: str = "local") -> dict[str, str]:
    item = {
        "attribution": attribution,
        "human_verification_decision_id": DIGEST,
        "human_verified_at": FETCHED,
        "human_verified_by": "local:owner",
        "purpose": "factual",
        "scope": scope,
        "target_version": DIGEST,
    }
    if field_id is not None:
        item["field_id"] = field_id
    return item


def _records(contract: InterchangeContract) -> dict[str, tuple[str, dict[str, Any]]]:
    part_fields = [
        stated("part.package_code", "added", value="SOIC-8"),
        stated(
            "physical.length",
            "added",
            value="0.0049",
            unit="m",
            validity={"valid_from": "2026-01-01T00:00:00Z", "valid_to": None},
        ),
        stated(
            "lifecycle.status",
            "changed",
            value="nrnd",
            verification=stamp("field", field_id="lifecycle.status"),
        ),
        stated("compliance.lead_free", "unchanged", value=True),
        emptied("physical.weight"),
        not_stated("physical.height"),
    ]
    objects = {
        "object-organization.json": _object(
            contract,
            "core.organization",
            ORG,
            [
                attribute(contract, "core.organization", "organization.tax_id", "EX123"),
                attribute(contract, "core.organization", "organization.country", "FI"),
            ],
            [stated("organization.name", "added", value="Example Instruments")],
            identifiers=[
                {"authority": "source_qualified", "namespace": "tax", "native_id": "EX123"}
            ],
            verification=stamp("record", attribution="external"),
        ),
        "object-product-family.json": _object(
            contract,
            "core.product_family",
            FAMILY,
            [
                attribute(contract, "core.product_family", "family.manufacturer", ORG),
                attribute(contract, "core.product_family", "family.name", "LM358"),
            ],
            [],
            state="merged",
            redirects=[SUCCESSOR],
        ),
        "object-product-model.json": _object(
            contract,
            "core.product_model",
            MODEL,
            [
                attribute(contract, "core.product_model", "model.manufacturer", ORG),
                attribute(contract, "core.product_model", "model.name", "LM358"),
            ],
            [],
            state="split",
            redirects=[SPLIT_LEFT, SPLIT_RIGHT],
        ),
        "object-manufacturer-part.json": _object(
            contract,
            "core.manufacturer_part",
            PART,
            [
                attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
                attribute(contract, "core.manufacturer_part", "part.mpn", "LM358DR"),
            ],
            part_fields,
            identifiers=[
                {"authority": "source_qualified", "namespace": "mpn", "native_id": "LM358DR"}
            ],
            verification=stamp("record"),
        ),
        "object-orderable-variant.json": _object(
            contract,
            "core.orderable_variant",
            VARIANT,
            [
                attribute(contract, "core.orderable_variant", "variant.part", PART),
                attribute(contract, "core.orderable_variant", "variant.packaging", "reel"),
                attribute(contract, "core.orderable_variant", "variant.ordering_suffix", "R"),
            ],
            [],
        ),
        "object-supplier-offer.json": _object(
            contract,
            "core.supplier_offer",
            OFFER,
            [
                attribute(contract, "core.supplier_offer", "offer.supplier", SUPPLIER),
                attribute(contract, "core.supplier_offer", "offer.sku", "296-1395-1-ND"),
            ],
            [],
        ),
        "object-document-reference.json": _object(
            contract,
            "core.document_reference",
            DOCUMENT,
            [
                attribute(contract, "core.document_reference", "document.number", "BST-EXAMPLE"),
                attribute(contract, "core.document_reference", "document.revision", "1"),
            ],
            [stated("document.sha256", "added", value=DIGEST)],
            state="retired",
        ),
    }
    observations = {
        "observation-price.json": _observation(
            "core.price_observation",
            OFFER,
            "core.supplier_offer",
            [
                stated("price.quantity", "added", value=100),
                stated("price.unit_price", "added", value="0.42"),
                stated("price.currency", "added", value="USD"),
                stated("price.customer_class", "added", value="list"),
                stated("price.observed_at", "added", value=FETCHED),
            ],
        ),
        "observation-stock.json": _observation(
            "core.stock_observation",
            OFFER,
            "core.supplier_offer",
            [
                stated("stock.kind", "added", value="on_hand"),
                stated("stock.quantity", "added", value=40),
                stated("stock.expected_on", "added", value="2026-02"),
                stated("stock.observed_at", "added", value=FETCHED),
            ],
        ),
        "observation-leadtime.json": _observation(
            "core.leadtime_observation",
            OFFER,
            "core.supplier_offer",
            [
                stated("leadtime.factory_days", "added", value=12),
                stated("leadtime.observed_at", "added", value=FETCHED),
            ],
        ),
        "observation-parameter.json": _observation(
            "core.parameter_observation",
            PART,
            "core.manufacturer_part",
            [
                stated("parameter.field_id", "added", value="electrical.vcc"),
                stated(
                    "parameter.min",
                    "added",
                    value="1.70",
                    qualifier="declared",
                    conditions={"temperature_k": 298},
                ),
                stated("parameter.unit", "added", value="V"),
                stated("parameter.qualifier", "added", value="measured"),
                stated("parameter.conditions", "added", value={"temperature_k": 298}),
                stated("parameter.normalized_unit", "added", value="V"),
            ],
        ),
    }
    relation = {
        "relation-substitute.json": (
            "relation_record",
            {
                "class": "core.substitute_relation",
                "contract_version": CONTRACT_VERSION,
                "fields": [
                    stated("substitute.kind", "added", value="drop_in"),
                    stated("substitute.declared_by", "added", value="manufacturer"),
                    stated("substitute.source_part", "unchanged", value=PART),
                    stated("substitute.target_part", "unchanged", value=OTHER_PART),
                ],
                "relation_type": "core.substitute",
                "source_class": "core.manufacturer_part",
                "source_kn_id": PART,
                "target_class": "core.manufacturer_part",
                "target_kn_id": OTHER_PART,
            },
        )
    }
    return {**objects, **observations, **relation}


def _object(
    contract: InterchangeContract,
    class_id: str,
    kn_id: str,
    attributes: list[dict[str, str]],
    fields: list[dict[str, Any]],
    *,
    state: str = "active",
    redirects: list[str] | None = None,
    identifiers: list[dict[str, str]] | None = None,
    verification: dict[str, str] | None = None,
) -> tuple[str, dict[str, Any]]:
    del contract
    document: dict[str, Any] = {
        "class": class_id,
        "classes": [held(class_id)],
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "identifiers": identifiers or [],
        "identity_attributes": attributes,
        "kn_id": kn_id,
        "lifecycle": {"redirects": redirects or [], "state": state},
    }
    if verification is not None:
        document["verification"] = verification
    return "object_record", document


def _observation(
    class_id: str, subject: str, subject_class: str, fields: list[dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    return (
        "observation_record",
        {
            "class": class_id,
            "contract_version": CONTRACT_VERSION,
            "fields": fields,
            "subject_class": subject_class,
            "subject_kn_id": subject,
        },
    )


def _loss(*, items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    body = [
        {
            "class": "core.manufacturer_part",
            "count": 1,
            "field_id": "physical.weight",
            "kind": "unrepresentable",
            "kn_id": PART,
            "reason": "counterpart has no mass",
        }
    ]
    return {"contract_version": CONTRACT_VERSION, "items": body if items is None else items}


def _manifest(
    contract: InterchangeContract,
    records: dict[str, tuple[str, dict[str, Any]]],
    loss: dict[str, Any],
    *,
    kind: str,
    watermark: str | None,
) -> dict[str, Any]:
    files = []
    for name in sorted(records):
        schema, document = records[name]
        payload = (canonical(document) + "\n").encode("ascii")
        files.append(
            {
                "class": document["class"],
                "count": 1,
                "media_type": "application/x-ndjson",
                "path": f"classes/{name.removesuffix('.json')}.jsonl",
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        )
        del schema
    return {
        "as_of": FETCHED,
        "contract_digest": contract.digest,
        "contract_version": CONTRACT_VERSION,
        "counts": {"files": len(files), "records": len(files)},
        "excluded_counts": [{"count": 0, "reason": reason} for reason in EXCLUSION_REASONS],
        "files": files,
        "generator_digest": hashlib.sha256(b"kn-interchange-fixture").hexdigest(),
        "kind": kind,
        "loss_report_sha256": hashlib.sha256(artifact_json(loss).encode("ascii")).hexdigest(),
        "producer_instance_id": "fixture",
        "rights": {"basis": "owner fixture", "holder": "owner", "profile": "permitted"},
        "scope": {"classes": sorted({item["class"] for item in files}), "filters": []},
        "watermark": watermark,
    }
