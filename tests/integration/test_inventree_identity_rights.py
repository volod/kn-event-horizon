"""The identity attributes and identifiers of an imported instance follow its captures."""

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from kn.evidence.ranking import Audience
from kn.interchange.export.evidenced import readable_identifiers
from kn.interchange.export.model import Snapshot
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.package_files import read_frame
from tests.integration.recapture_support import Instance
from tests.integration.stated_source import CONTRACT
from tests.integration.test_inventree_matching import Runner, imported
from tests.integration.test_inventree_recapture import PURGE
from tests.interchange.inventree.import_support import ProfileFile, claims
from tests.interchange.inventree.planted import PUBLISHED, bind, text, vendor, write

__all__ = ["imported"]
MPN, NAME = "SMA-R0603-10K", "Seed Maker Alpha"
OWNER = Audience(rights=frozenset({"owner_private"}))
OUTSIDE = Audience(rights=frozenset({"CC0-1.0"}))


def _snapshot(engine: Engine) -> Snapshot:
    with engine.connect() as connection:
        return read_snapshot(connection, "internal")


def _package(engine: Engine, audience: Audience = OWNER) -> bytes:
    return build_package(_snapshot(engine), CONTRACT, audience, producer_instance_id="fixture")


def _identifiers(engine: Engine, audience: Audience) -> int:
    """How many identifiers the audience may read. A package holds none that names a KN ID."""
    objects = _snapshot(engine).objects
    return sum(len(readable_identifiers(item.identifiers, audience)) for item in objects)


def _named(payload: bytes) -> dict[str, int]:
    """How many attributes and identifiers the objects of a package state."""
    records = [line for line in read_frame(payload).lines()]
    text_of = b"\n".join(line if isinstance(line, bytes) else line.encode() for line in records)
    return {
        "attributes": text_of.count(b'"normalizer"'),
        "identifiers": text_of.count(b'"native_id"'),
        "objects": text_of.count(b'"lifecycle"'),
    }


def test_an_import_is_nameless_outside_its_audience_and_after_its_expiry(
    instance: Instance,
) -> None:
    instance.run()
    held = _named(_package(instance.engine))
    assert held["objects"] == 22 and _identifiers(instance.engine, OWNER) == 18
    assert _identifiers(instance.engine, OUTSIDE) == 0
    nothing = {"attributes": 0, "identifiers": 0, "objects": 0}
    outside = _package(instance.engine, OUTSIDE)
    assert _named(outside) == nothing
    assert MPN.encode() not in outside and NAME.encode() not in outside
    instance.sweep(until=1)
    assert _named(_package(instance.engine, Audience())) == nothing
    assert _identifiers(instance.engine, Audience()) == 0
    instance.rebuilds_give_the_same()
    assert _named(_package(instance.engine, Audience())) == nothing
    instance.run()
    assert _named(_package(instance.engine)) == held
    instance.rebuilds_give_the_same()
    assert _named(_package(instance.engine)) == held


def test_purged_names_stay_out_when_a_later_page_repeats_them(instance: Instance) -> None:
    instance.run()
    instance.sweep(until=1, policy=PURGE)
    changed = instance.site.one("manufacturer_part", 1)
    changed.update(description="A new text", updated="2026-12-10 10:00")
    instance.run()
    assert {row["value_text"] for row in claims(instance.engine)} >= {"A new text"}
    left = _package(instance.engine, Audience())
    assert MPN.encode() not in left and NAME.encode() not in left
    instance.rebuilds_give_the_same()
    assert _named(_package(instance.engine, Audience())) == _named(left)


def test_a_name_that_kn_wrote_is_no_evidence_when_it_comes_back(
    import_engine: sa.Engine, instance_profile: ProfileFile, imported: Runner
) -> None:
    maker = vendor(
        import_engine,
        instance_profile,
        "core.organization",
        "org",
        {"organization.name": text(NAME)},
    )
    company = bind(instance_profile, "company", "core.organization", "1", maker)
    write(instance_profile, company, "organization.name", NAME, PUBLISHED)
    assert imported()["exchange"]["echoes"] == 1
    assert NAME.encode() in _package(import_engine, Audience())
    assert NAME.encode() not in _package(import_engine, OWNER)
