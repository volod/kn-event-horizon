"""What KN holds before an import: a vendor's objects, bindings, and values that KN wrote."""

from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from pydantic import JsonValue

from kn.archive import Archive
from kn.engine.loader import load_records
from kn.engine.mapping.model import MappedRecord
from kn.engine.profile import deployed_contracts
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.identity.matching.observe import Observation, Reading
from kn.identity.model import SourceKey
from kn.identity.profiles import load_profiles
from kn.identity.tracking.delivery import Delivery, Statement
from kn.interchange.ledger.model import Binding, FieldOwner, Provenance
from kn.interchange.load import load
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Write
from kn.interchange.sync.session import Session
from tests.integration.harness import ROOT
from tests.interchange.inventree.import_support import INSTANCE, VENDOR, ProfileFile
from tests.sample_keys import archive_id, sample_key

PUBLISHED = datetime(2026, 11, 1, 12, tzinfo=UTC)


def vendor(
    engine: sa.Engine,
    profile: ProfileFile,
    class_id: str,
    key: str,
    fields: dict[str, Any],
    observed: dict[str, Any] | None = None,
    conditions: dict[str, JsonValue] | None = None,
) -> str:
    """One object that a manufacturer's own source stated before the import, and one observation of it
    with its conditions."""
    record = SourceKey(source=VENDOR, key=key)
    statements = tuple(
        Statement(
            field_id=name,
            value=value,
            original_value=None,
            locator=f"/{name}",
            conditions=stated or {},
        )
        for values, stated in ((fields, None), (observed or {}, conditions))
        for name, value in values.items()
    )
    delivery = Delivery(
        record=record,
        ordering="fetch",
        fetch_id=archive_id("fixture:vendor"),
        archive_record_id=archive_id("fixture:vendor"),
        fetched_at=PUBLISHED,
        origin_uri="https://vendor.example.com/parts",
        locator_kind="json_pointer",
        rights="internal",
        code_digest="c" * 64,
        contract_digest="d" * 64,
        assertion_type="declared",
        evidence_class="primary",
        statements=statements,
    )
    match = load_profiles(ROOT)[class_id]
    known = {item.field_id for item in match.attributes}
    readings = tuple(
        Reading(field_id=name, value=getattr(value, "text", None) or value.kn_id)
        for name, value in fields.items()
        if name in known
    )
    observation = Observation(
        record=record, version="1", observed_at=PUBLISHED, attributes=readings
    )
    mapped = MappedRecord("/", class_id, observation, delivery)
    journal = Journal(profile.data_dir)
    with engine.begin() as connection:
        load_records(
            connection, journal, Archive.configured(), [(match, [mapped])], deployed_contracts()
        )
    owner = journal.state().link_owner(record)
    assert owner is not None
    return owner


def text(value: str) -> TextValue:
    return TextValue(text=value, language="en")


def _session(profile: ProfileFile) -> Session:
    provenance = Provenance(
        sample_key("claim"), "https://example.com/plan", PUBLISHED, "owner_private", "1"
    )
    return Session(profile.data_dir, INSTANCE, load(ROOT), provenance)


def bind(
    profile: ProfileFile,
    resource: str,
    class_id: str,
    key: str,
    kn_id: str | None,
    series: str = "",
    template_key: str | None = None,
) -> Binding:
    session = _session(profile)
    binding = Binding(
        counterpart_id=INSTANCE,
        resource=resource,
        class_id=class_id,
        counterpart_key=key,
        kn_id=kn_id,
        binding_version="1",
        bound_at=PUBLISHED,
        status="active",
        redirect_state="none",
        redirect_kn_id=None,
        ended_at=None,
        rights="owner_private",
        provenance=session.provenance,
        series=series,
        template_key=template_key,
    )
    session.bind(binding)
    return binding


class Counterpart:
    """What KN wrote, read back unchanged."""

    def __init__(self) -> None:
        self.value = ""

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.value = value

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.value


def write(
    profile: ProfileFile, binding: Binding, field_id: str, value: object, at: datetime
) -> None:
    """KN writes one field of a bound object, as an approved plan will."""
    session = _session(profile)
    owners = {(row.resource, row.field_id) for row in session.rows().owners}
    if (binding.resource, field_id) not in owners:
        session.own(
            FieldOwner(
                INSTANCE, binding.resource, binding.class_id, field_id, "kn", "owner_private"
            )
        )
    session.perform(
        Counterpart(),
        Write(
            binding=binding,
            field_id=field_id,
            owner="kn",
            base=snapshot("1", None),
            after=snapshot("2", value),
            recorded_at=at,
            rights="owner_private",
        ),
    )
