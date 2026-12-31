"""Shared mapping inputs for the network-free engine mapping and quality tests."""

from datetime import UTC, datetime
from typing import Any

from kn.archive.model import BatchKey, Metadata, Retention
from kn.engine.mapping.model import Context
from kn.engine.mapping.rules import MappingRules, compile_mapping
from tests.sample_keys import archive_id

SOURCE = "space:fixture-snapshot"
FETCHED = datetime(2026, 5, 1, 12, tzinfo=UTC)
FINGERPRINT = "f" * 64


def mapping(**changes: Any) -> dict[str, Any]:
    """Every mapping rule type over one synthetic record shape."""
    return {
        "record_key": ["id"],
        "version_field": "revision",
        "fields": [
            {"native": "name", "field_id": "fixture.record.name"},
            {"native": "mass", "field_id": "fixture.record.mass", "unit": "g"},
            {"native": "count", "field_id": "fixture.record.count", "type": "number"},
            {"native": "active", "field_id": "fixture.record.active", "type": "boolean"},
            {"native": "launched", "field_id": "fixture.record.launched", "type": "date"},
            {"native": "status", "field_id": "fixture.record.status"},
            {"native": "code", "field_id": "fixture.record.code"},
            {
                "native": "documents",
                "field_id": "fixture.record.documents",
                "cardinality": "many",
            },
        ],
        "codes": [
            {
                "native": "status",
                "code": "001",
                "concept": "fixture.status.active",
                "mapping_type": "exactMatch",
            },
            {
                "native": "status",
                "code": "R",
                "concept": "fixture.status.retired",
                "mapping_type": "closeMatch",
            },
        ],
        "classes": [
            {"native": "satellite", "class_id": "fixture.record"},
            {"native": "operator", "class_id": "fixture.operator"},
        ],
        "relations": [{"native": "operator", "relation_id": "fixture.record.operated_by"}],
        "identifiers": [
            {
                "native": "cospar",
                "namespace": "cospar",
                "issuing_authority": "COSPAR",
                "authority_level": "authoritative",
            }
        ],
        "identity_attributes": [
            {
                "native": "code",
                "field_id": "fixture.record.code",
                "normalizer": "casefold-v1",
                "comparator": "exact",
                "authority_level": "source_qualified",
            }
        ],
        "time_fields": [
            {"native": "updated", "semantics": "updated_at", "timezone": "UTC"},
            {"native": "published", "semantics": "published_at"},
            {"native": "from", "semantics": "valid_from", "timezone": "Europe/Kyiv"},
            {"native": "until", "semantics": "valid_to", "format": "%d.%m.%Y", "timezone": "UTC"},
        ],
        **changes,
    }


def rules(**changes: Any) -> MappingRules:
    return compile_mapping(mapping(**changes), ())


def capture(number: int = 1) -> Metadata:
    return Metadata(
        key="response",
        batch=BatchKey(domain="space", source_id=SOURCE, run_id="run-1", batch_id="snapshot"),
        record_id=archive_id(f"record-{number}"),
        fetch_id=archive_id(number),
        origin_uri="https://fixture.localhost/records",
        fetched_at=FETCHED,
        kind="response",
        status=200,
        mime_type="application/json",
        payload_sha256="a" * 64,
        payload_size=1,
        config_sha256="b" * 64,
        code_sha256="c" * 64,
        retention=Retention(access="internal", deletion_scope="space.fixture-snapshot"),
        http=None,
        request_sha256=None,
        revisit_of=None,
        decoded_size=1,
    )


def context(number: int = 1) -> Context:
    return Context(SOURCE, capture(number), FINGERPRINT)


def native(**changes: Any) -> dict[str, Any]:
    return {
        "id": "sat-1",
        "revision": 3,
        "name": "Sich-2",
        "mass": "176500",
        "count": 4,
        "active": True,
        "launched": "2011-08",
        "status": "001",
        "documents": ["a.pdf", "b.pdf", "a.pdf"],
        "operator": "op-1",
        "cospar": "2011-044A",
        "code": "SICH2",
        "updated": "2026-04-30T10:00:00",
        "published": "2026-04-29T08:15+03:00",
        "from": "2011-08-17",
        "until": "01.01.2030",
        **changes,
    }
