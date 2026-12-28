"""An object with several classes is one KN ID in the package, with one record for each class."""

import io
import json
from datetime import UTC, datetime
from typing import Any
from zipfile import ZipFile

import pytest

from kn.evidence.ranking import Audience
from kn.identity.events import Event, event
from kn.identity.model import (
    Attribute,
    ClassStated,
    Link,
    Merge,
    Mint,
    Payload,
    Reclassify,
    SourceKey,
)
from kn.identity.projection import rows
from kn.identity.state import replay
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import Reading, Snapshot
from kn.interchange.export.package import build_package, verify_bytes
from kn.interchange.export.render import NO_KEY
from kn.interchange.load import load
from kn.interchange.validate import validate
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import (
    MODEL,
    ORG,
    PART,
    assemble_rows,
    examples,
    held,
    provenance,
)

CONTRACT = load(discover_project_root())
PART_CLASS, MODEL_CLASS = "core.manufacturer_part", "core.product_model"
FAMILY_CLASS, LOCAL_CLASS = "core.product_family", "local.sensor"
AS_OF = "2026-06-15T00:00:00Z"
START, END = "2026-01-01T00:00:00Z", "2026-01-31T00:00:00Z"


def _snapshot(*payloads: Payload, readings: tuple[tuple[str, Reading], ...] = ()) -> Snapshot:
    """A part that another source also states as a model, and then these changes."""
    first, second = SourceKey(source="fixture", key="1"), SourceKey(source="other", key="1")
    history: tuple[Payload, ...] = (
        Mint(kn_id=PART, entity_class=PART_CLASS, anchor=first),
        _attribute("part.manufacturer", ORG, "identifier-v1", first),
        _attribute("part.mpn", "LM358DR", "mpn-v1", first),
        Link(record=second, kn_id=PART, method="existing_link"),
        ClassStated(kn_id=PART, entity_class=MODEL_CLASS, record=second),
        _attribute("model.manufacturer", ORG, "identifier-v1", second),
        _attribute("model.name", "LM358", "casefold-v1", second),
    )
    events: list[Event] = []
    for payload in (*history, *payloads):
        later = isinstance(payload, Merge | Reclassify)
        events.append(
            event(
                payload,
                previous=events[-1] if events else None,
                occurred_at=datetime(2026, 1, 31 if later else 1, tzinfo=UTC),
                actor="engine:fixture",
                reason="Fixture",
                evidence="archive:fixture",
                decision_ref="decision:fixture" if later else None,
            )
        )
    return assemble_rows(rows(replay(events)), readings, as_of=AS_OF)


def _attribute(field_id: str, value: str, normalizer: str, record: SourceKey) -> Attribute:
    return Attribute(
        kn_id=PART,
        field_id=field_id,
        original=value,
        normalized=value,
        normalizer=normalizer,
        profile_digest="a" * 64,
        record=record,
    )


def _exported(snapshot: Snapshot) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The records of the part by class, and the losses, of a package that validates."""
    audience = Audience(name="shared", rights=frozenset({"CC0-1.0"}))
    payload = build_package(snapshot, CONTRACT, audience, producer_instance_id="fixture")
    verify_bytes(payload, CONTRACT)
    found = {}
    with ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if name.startswith("classes/"):
                for line in archive.read(name).splitlines():
                    record = json.loads(line)
                    assert record["kn_id"] == PART
                    found[record["class"]] = record
        losses = json.loads(archive.read("loss-report.json"))["items"]
    return found, losses


def _reading(field_id: str, value: str) -> tuple[str, Reading]:
    reading = Reading(field_id, "added", value, True, provenance=provenance(), rights="CC0-1.0")
    return PART, reading


def test_an_object_has_one_record_for_each_class_with_the_fields_of_that_class() -> None:
    values = (_reading("part.series", "LM"), _reading("lifecycle.status", "active"))
    found, losses = _exported(_snapshot(readings=values))
    assert losses == []
    both = [{**held(name), "valid_from": START} for name in (PART_CLASS, MODEL_CLASS)]
    assert [record["classes"] for record in found.values()] == [both, both]
    attributes = {
        name: [item["field_id"] for item in record["identity_attributes"]]
        for name, record in found.items()
    }
    assert attributes == {
        PART_CLASS: ["part.manufacturer", "part.mpn"],
        MODEL_CLASS: ["model.manufacturer", "model.name"],
    }
    fields = [item["field_id"] for record in found.values() for item in record["fields"]]
    assert sorted(fields) == ["lifecycle.status", "part.series"]


def test_an_ended_class_has_no_record_but_keeps_its_validity() -> None:
    ended = Reclassify(kn_id=PART, ended=MODEL_CLASS)
    found, losses = _exported(_snapshot(ended))
    assert (list(found), losses) == ([PART_CLASS], [])
    assert found[PART_CLASS]["classes"] == [held(PART_CLASS), held(MODEL_CLASS, END)]


def test_a_merged_object_still_states_what_it_was() -> None:
    record = SourceKey(source="fixture", key="survivor")
    survivor = Mint(kn_id=MODEL, entity_class=LOCAL_CLASS, anchor=record)
    snapshot = _snapshot(survivor, Merge(kn_id=PART, survivor=MODEL))
    states = {(item.kn_id, item.class_id): item.state for item in snapshot.objects}
    assert states == {
        (PART, PART_CLASS): "merged",
        (PART, MODEL_CLASS): "merged",
        (MODEL, PART_CLASS): "active",
        (MODEL, MODEL_CLASS): "active",
        (MODEL, LOCAL_CLASS): "active",
    }
    (former, *_rest) = (item for item in snapshot.objects if item.kn_id == PART)
    assert former.classes == (held(PART_CLASS, END), held(MODEL_CLASS, END))


def test_a_class_without_a_complete_key_is_a_loss_and_the_rest_is_exported() -> None:
    """A review adds a class before any source states the attributes that identify it."""
    found, losses = _exported(_snapshot(Reclassify(kn_id=PART, added=FAMILY_CLASS)))
    assert set(found) == {PART_CLASS, MODEL_CLASS}
    assert [(item["reason"], item["count"]) for item in losses] == [(NO_KEY, 1)]


@pytest.mark.parametrize(
    "classes",
    [
        [],
        [held(MODEL_CLASS)],
        [held(PART_CLASS, "2025-12-31T00:00:00Z")],
        [{**held(PART_CLASS), "valid_from": "9999-12-31T23:59:59-01:00"}],
    ],
)
def test_a_record_with_unusable_classes_is_refused(classes: list[dict[str, Any]]) -> None:
    schema, document = examples(CONTRACT)["object-manufacturer-part.json"]
    validate(document, schema, CONTRACT)
    with pytest.raises(InterchangeError, match="classes"):
        validate({**document, "classes": classes}, schema, CONTRACT)
