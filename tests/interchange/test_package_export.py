"""Export one rebuilt snapshot: lifecycle, changes, review metadata, and rights."""

import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import pytest

from kn.evidence.ranking import Audience
from kn.identity.events import event
from kn.identity.model import Attribute, Merge, Mint, Retire, SourceKey
from kn.identity.projection import rows
from kn.identity.state import replay
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import Reading, Snapshot
from kn.interchange.export.package import (
    PACKAGE_NAME,
    PARTIAL_NAME,
    build_package,
    publish_package,
    verify_bytes,
    verify_package,
)
from kn.interchange.export.query import assemble
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import DIGEST, FAMILY, ORG, PART, SUCCESSOR, provenance, stamp

EARLY = datetime(2026, 1, 1, tzinfo=UTC)
LATE = datetime(2026, 6, 1, tzinfo=UTC)
AS_OF = "2026-06-15T00:00:00Z"
EARLY_CHANGE = "2026-01-15T00:00:00Z"
LATE_CHANGE = "2026-06-01T00:00:00Z"
SECRET = "secret-note"
PUBLIC = "public-note"
PROFILE = "a" * 64
_AUDIENCE = Audience(name="shared", rights=frozenset({"CC0-1.0"}))


def test_two_exports_of_one_snapshot_match_and_verify() -> None:
    contract = load(discover_project_root())
    snapshot = _snapshot()
    first = build_package(snapshot, contract, _AUDIENCE, producer_instance_id="fixture")
    second = build_package(snapshot, contract, _AUDIENCE, producer_instance_id="fixture")
    assert first == second
    report = verify_bytes(first, contract)
    assert report["records"] == 4
    assert report["files"] == 3
    manifest = _manifest(first)
    assert (manifest["kind"], manifest["watermark"]) == ("full", None)
    family, part = (
        _record(first, "core.product_family", FAMILY),
        _record(first, "core.manufacturer_part", PART),
    )
    assert family["lifecycle"] == {"redirects": [SUCCESSOR], "state": "merged"}
    assert part["lifecycle"] == {"redirects": [], "state": "retired"}
    described = _field(part, "part.description_short")
    assert described["validity"] == {"valid_from": EARLY_CHANGE, "valid_to": None}
    reviewed = _field(part, "lifecycle.status")
    assert reviewed["verification"]["purpose"] == "factual"
    assert reviewed["verification"]["target_version"] == DIGEST
    assert "comment" not in reviewed["verification"]
    assert "verification" not in _field(part, "part.series")
    assert SECRET.encode() not in first
    assert b"not-a-part-field" not in first
    assert b"missing-field" not in first
    assert _loss(first, "rights_excluded")
    assert _loss(first, "unrepresentable")["field_id"] == "organization.name"
    assert _loss(first, "verification_unsupported")


@pytest.mark.parametrize(
    ("namespace", "native"),
    [
        ("part.mpn", "local-key-1"),
        ("private", "two words"),
        ("private", f"maker/{ORG}/part"),
        ("private", f"maker/{ORG.upper()}/part"),
    ],
)
def test_export_counts_only_unusable_identifiers(namespace: str, native: str) -> None:
    contract = load(discover_project_root())
    kept = {
        "namespace": "supplier",
        "native_id": "kn:catalogue-1",
        "authority": "source_qualified",
        "valid_from": EARLY_CHANGE,
        "valid_to": LATE_CHANGE,
    }
    rejected = {"namespace": namespace, "native_id": native, "authority": "weak"}
    original = next(item for item in _snapshot().objects if item.kn_id == PART)
    part = replace(original, readings=(), identifiers=(kept, rejected))
    snapshot = Snapshot(AS_OF, (part,))
    payload = build_package(snapshot, contract, _AUDIENCE, producer_instance_id="fixture")
    assert _record(payload, part.class_id, PART)["identifiers"] == [kept]
    assert native.encode() not in payload
    loss = _loss(payload, "unrepresentable")
    assert (loss["kn_id"], loss["count"]) == (PART, 1)
    assert "identifier" in loss["reason"]
    assert {"reason": "unrepresentable", "count": 1} in _manifest(payload)["excluded_counts"]
    assert part.identifiers == (kept, rejected)


def test_a_class_filter_keeps_only_the_named_classes() -> None:
    contract = load(discover_project_root())
    payload = build_package(
        _snapshot(),
        contract,
        _AUDIENCE,
        producer_instance_id="fixture",
        classes=frozenset({"core.manufacturer_part"}),
    )
    manifest = _manifest(payload)
    assert manifest["scope"]["classes"] == ["core.manufacturer_part"]
    assert _record(payload, "core.manufacturer_part", PART)["lifecycle"]["state"] == "retired"


def test_the_scope_names_every_class_the_export_covered_even_without_records() -> None:
    contract = load(discover_project_root())
    covered = sorted(contract.classes_by_id)
    full = _manifest(
        build_package(_snapshot(), contract, _AUDIENCE, producer_instance_id="fixture")
    )
    assert full["scope"]["classes"] == covered
    assert {item["class"] for item in full["files"]} < set(covered)
    empty = _manifest(
        build_package(
            Snapshot(as_of=AS_OF),
            contract,
            _AUDIENCE,
            producer_instance_id="fixture",
            classes=frozenset({"core.organization", "core.price_observation", "core.unknown"}),
        )
    )
    assert empty["scope"]["classes"] == ["core.organization", "core.price_observation"]
    assert empty["files"] == []


def test_a_failed_check_never_publishes_the_package(tmp_path: Path) -> None:
    contract = load(discover_project_root())
    payload = build_package(_snapshot(), contract, _AUDIENCE, producer_instance_id="fixture")
    calls = {"count": 0}

    def check(body: bytes) -> None:
        calls["count"] += 1
        if calls["count"] == 2:
            raise _discard()
        verify_bytes(body, contract)

    with pytest.raises(InterchangeError):
        publish_package(tmp_path, payload, check)
    assert not (tmp_path / "interchange").exists() or not any(
        (tmp_path / "interchange").rglob(PACKAGE_NAME)
    )
    assert not any((tmp_path / "interchange").rglob(PARTIAL_NAME))
    path = publish_package(tmp_path, payload, lambda body: verify_bytes(body, contract))
    assert path.name == PACKAGE_NAME
    assert path.read_bytes() == payload
    assert publish_package(tmp_path, payload, lambda body: verify_bytes(body, contract)) == path


def test_validate_refuses_a_partial_or_tampered_package(tmp_path: Path) -> None:
    contract = load(discover_project_root())
    payload = build_package(_snapshot(), contract, _AUDIENCE, producer_instance_id="fixture")
    path = tmp_path / "package.zip"
    path.write_bytes(payload)
    assert verify_package(path, contract)["records"] == 4
    path.write_bytes(payload[:40])
    with pytest.raises(InterchangeError):
        verify_package(path, contract)
    broken = bytearray(payload)
    broken[-20] ^= 0x01
    path.write_bytes(bytes(broken))
    with pytest.raises(InterchangeError):
        verify_package(path, contract)
    link = tmp_path / "linked.zip"
    link.symlink_to(path)
    with pytest.raises(InterchangeError):
        verify_package(link, contract)


def _snapshot() -> Snapshot:
    state = replay(_history())
    projected = rows(state)
    contract_snapshot = assemble(
        projected["objects"],
        projected["redirects"],
        projected["identifiers"],
        projected["attributes"],
        projected["lifecycle_events"],
        [(PART, reading) for reading in _readings()],
        as_of=AS_OF,
    )
    part = next(item for item in contract_snapshot.objects if item.kn_id == PART)
    assert part.state == "retired"
    assert part.attributes
    family = next(item for item in contract_snapshot.objects if item.kn_id == FAMILY)
    assert family.state == "merged"
    assert family.redirects == (SUCCESSOR,)
    assert {item["field_id"] for item in family.attributes} >= {
        "family.manufacturer",
        "family.name",
    }
    return contract_snapshot


_ANCHORS = {ORG: "org", FAMILY: "family", SUCCESSOR: "successor", PART: "part"}


def _history() -> tuple[object, ...]:
    result: list[object] = []

    def add(payload: object, when: datetime) -> None:
        result.append(
            event(
                payload,
                previous=result[-1] if result else None,
                occurred_at=when,
                actor="engine:fixture",
                reason="Fixture history",
                evidence="archive:fixture",
                decision_ref="decision:fixture",
            )
        )

    add(_mint(ORG, "core.organization"), EARLY)
    add(_mint(FAMILY, "core.product_family"), EARLY)
    add(_mint(SUCCESSOR, "core.product_family"), EARLY)
    add(_mint(PART, "core.manufacturer_part"), EARLY)
    add(_name(ORG, "organization.name", "Example Instruments", "legal-name-v1"), EARLY)
    add(_name(FAMILY, "family.manufacturer", ORG, "identifier-v1"), EARLY)
    add(_name(FAMILY, "family.name", "LM358", "casefold-v1"), EARLY)
    add(_name(SUCCESSOR, "family.manufacturer", ORG, "identifier-v1"), EARLY)
    add(_name(SUCCESSOR, "family.name", "LM358 successor", "casefold-v1"), EARLY)
    add(_name(PART, "part.manufacturer", ORG, "identifier-v1"), EARLY)
    add(_name(PART, "part.mpn", "LM358DR", "mpn-v1"), EARLY)
    add(Merge(kn_id=FAMILY, survivor=SUCCESSOR), LATE)
    add(Retire(kn_id=PART), LATE)
    return tuple(result)


def _mint(kn_id: str, class_id: str) -> Mint:
    anchor = SourceKey(source="fixture", key=_ANCHORS[kn_id])
    return Mint(kn_id=kn_id, entity_class=class_id, anchor=anchor)


def _name(kn_id: str, field_id: str, value: str, normalizer: str) -> Attribute:
    return Attribute(
        kn_id=kn_id,
        field_id=field_id,
        original=value,
        normalized=value,
        normalizer=normalizer,
        profile_digest=PROFILE,
        record=SourceKey(source="fixture", key=_ANCHORS[kn_id]),
    )


def _readings() -> tuple[Reading, ...]:
    reviewed = stamp("field", field_id="lifecycle.status")
    reviewed["comment"] = "keep-purpose"
    return (
        _text("part.description_short", "changed", PUBLIC, LATE_CHANGE, validity=True),
        _text("part.description_long", "changed", SECRET, LATE_CHANGE, rights="owner_private"),
        _text("part.series", "unchanged", "old-series", EARLY_CHANGE, null_stamp=True),
        _text("lifecycle.status", "changed", "nrnd", LATE_CHANGE, verification=reviewed),
        Reading(
            field_id="physical.weight",
            change="emptied",
            provenance=provenance(),
            rights="CC0-1.0",
            source_id="fixture:part",
            changed_at=LATE_CHANGE,
        ),
        Reading(
            field_id="physical.height",
            change="not_stated",
            rights="CC0-1.0",
            source_id="fixture:part",
            changed_at=LATE_CHANGE,
        ),
        _text("organization.name", "added", "not-a-part-field", LATE_CHANGE),
        _text("part.not_in_catalog", "added", "missing-field", LATE_CHANGE),
    )


def _text(
    field_id: str,
    change: str,
    value: str,
    changed_at: str,
    *,
    rights: str = "CC0-1.0",
    validity: bool = False,
    verification: dict[str, str] | None = None,
    null_stamp: bool = False,
) -> Reading:
    return Reading(
        field_id=field_id,
        change=change,
        value=value,
        has_value=True,
        has_validity=validity,
        valid_from=EARLY_CHANGE if validity else None,
        valid_to=None,
        provenance=provenance(),
        verification=(
            {
                "human_verification_decision_id": None,
                "human_verified_at": None,
                "human_verified_by": None,
            }
            if null_stamp
            else verification
        ),
        rights=rights,
        source_id="fixture:part",
        changed_at=changed_at,
    )


def _record(payload: bytes, class_id: str, kn_id: str) -> dict[str, object]:
    with ZipFile(io.BytesIO(payload)) as archive:
        lines = archive.read(f"classes/{class_id}.jsonl").splitlines()
    for line in lines:
        document = json.loads(line)
        if document["kn_id"] == kn_id:
            return document
    raise AssertionError(kn_id)


def _field(document: dict[str, object], field_id: str) -> dict[str, object]:
    fields = document["fields"]
    assert isinstance(fields, list)
    return next(item for item in fields if item["field_id"] == field_id)


def _manifest(payload: bytes) -> dict[str, object]:
    with ZipFile(io.BytesIO(payload)) as archive:
        return json.loads(archive.read("manifest.json"))


def _loss(payload: bytes, kind: str) -> dict[str, object]:
    with ZipFile(io.BytesIO(payload)) as archive:
        document = json.loads(archive.read("loss-report.json"))
    return next(item for item in document["items"] if item["kind"] == kind)


def _discard() -> InterchangeError:
    from kn.interchange.errors import problem

    return InterchangeError([problem((), "package", "discard a partial package")])


def test_rebuilt_objects_keep_merged_and_retired_identity() -> None:
    snapshot = _snapshot()
    assert snapshot.as_of == AS_OF
    assert {item.kn_id for item in snapshot.objects} == {ORG, FAMILY, SUCCESSOR, PART}
