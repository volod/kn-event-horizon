"""Group acceptance: recover the history of two sources with no surviving SQL projection."""

import io
import zipfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.contracts.registry import registered_contracts
from kn.engine import loader
from kn.evidence import ranking
from kn.evidence.ranking import Audience
from kn.identity import store
from kn.identity.journal import Journal
from kn.identity.model import Merge
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.review.facts import refresh
from tests.integration.stated_records import organization, part
from tests.integration.stated_source import CONTRACT, RANKS, StatedSource, evidence_rows
from tests.integration.test_identity_lifecycle import _decision_ids, _submit
from tests.integration.test_model_baseline import _snapshot
from tests.interchange.builders import PART
from tests.interchange.inventree import import_support
from tests.interchange.inventree.import_support import (
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    facts,
    objects,
    rebuild_all,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.supply_package import PRODUCER

NAMES = ("Alpha Components", "Alpha Components Ltd")
TWIN_NAMES = ("Alpha duplicate", "Alpha duplicate, corrected")
NAME, WEBSITE = "organization.name", "organization.website"
WITHDRAWN = "https://withdrawn.invalid"
PRIVATE_PRICE = "91.73"
PUBLIC = Audience(rights=frozenset({"CC0-1.0"}))
SUPPLIER = 3
INTERRUPTED_AT = 20
# The 22 objects of the seeded catalogue, and two of the public source.
OBJECTS = 24


@pytest.fixture
def vendor(
    import_engine: sa.Engine, instance_profile: ProfileFile, monkeypatch: pytest.MonkeyPatch
):
    """A public source beside the private instance. Each rebuild takes its records again."""
    ranks = ranking.RankTable((*import_support.RANKS.overrides, *RANKS.overrides))
    monkeypatch.setattr(ranking.RankTable, "read", classmethod(lambda _cls: ranks))
    with import_engine.connect() as connection:
        source = StatedSource(connection, instance_profile.data_dir)
        with source.replayed():
            yield source


def _interrupted(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The process ends inside the transaction of the first import."""
    track, calls = loader.track, []

    def stopped(*given: Any, **named: Any) -> Any:
        calls.append(None)
        if len(calls) == INTERRUPTED_AT:
            raise KeyboardInterrupt
        return track(*given, **named)

    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", stopped)
        with pytest.raises(KeyboardInterrupt):
            run(profile, caplog)
    assert Journal(profile.data_dir).read()
    assert not [row for row in claims(engine) if row["source_id"] == SOURCE]


def _company(profile: ProfileFile, pk: int) -> str:
    (found,) = (
        row.kn_id
        for row in current_ledger(profile).bindings
        if (row.resource, row.counterpart_key) == ("company", str(pk))
    )
    return found


def _current(engine: sa.Engine, kn_id: str, field_id: str) -> tuple[str | None, str | None]:
    """The text of the current fact, and why it has none."""
    (fact,) = (row for row in facts(engine, kn_id, field_id) if row["knowledge_to"] is None)
    by_key = {row["claim_key"]: row["value_text"] for row in claims(engine)}
    return by_key.get(fact["claim_key"]), fact["unresolved_reason"]


def _changes(engine: sa.Engine, kn_id: str, field_id: str) -> set[tuple[str | None, str]]:
    return {
        (row["value_text"], row["change_kind"])
        for row in claims(engine)
        if (row["kn_id"], row["field_id"]) == (kn_id, field_id)
    }


def _expected(engine: sa.Engine, data: Path, owner: str, twin: str) -> None:
    assert Journal(data).state().resolve(twin) == (owner,)
    assert twin not in objects(engine) and len(objects(engine)) == OBJECTS
    assert _changes(engine, owner, WEBSITE) == {(WITHDRAWN, "added"), (None, "emptied")}
    # The late name of the merged record belongs to the survivor, where a person settles the two.
    assert _changes(engine, twin, NAME) == {(TWIN_NAMES[0], "added")}
    assert _changes(engine, owner, NAME) == {
        (NAMES[0], "added"),
        (NAMES[1], "changed"),
        (TWIN_NAMES[1], "changed"),
    }
    assert _current(engine, owner, NAME) == (None, "conflict")
    (price,) = (row for row in claims(engine) if str(row["value_number"]).startswith(PRIVATE_PRICE))
    assert (price["field_id"], price["rights"]) == ("price.unit_price", "owner_private")
    assert _current(engine, PART, "part.mpn") == ("LM358DR", None)
    with engine.connect() as connection:
        assert len(_decision_ids(connection)) == 1
        _public(connection)


def _public(connection: sa.Connection) -> None:
    found = read_snapshot(connection, "internal")
    # The natural keys of an InvenTree import have no wire form, so a package with them is refused.
    bare = tuple(replace(item, identifiers=()) for item in found.objects)
    snapshot = replace(found, objects=bare)

    def content(audience: Audience) -> bytes:
        payload = build_package(
            snapshot, CONTRACT, audience, producer_instance_id=PRODUCER, watermark=None
        )
        with zipfile.ZipFile(io.BytesIO(payload)) as package:
            return b"\n".join(package.read(name) for name in package.namelist())

    public, private = content(PUBLIC), content(Audience())
    assert b"LM358DR" in public
    assert PRIVATE_PRICE.encode() in private and PRIVATE_PRICE.encode() not in public
    assert WITHDRAWN.encode() not in public


def _projection(engine: sa.Engine) -> tuple[Any, ...]:
    with engine.connect() as connection:
        return (
            evidence_rows(connection),
            _snapshot(connection, [store.contract()]),
            _decision_ids(connection),
        )


def _durable(root: Path) -> dict[Path, bytes]:
    return {
        p.relative_to(root): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and (p.suffix == ".jsonl" or "archive" in p.parts)
    }


@pytest.mark.heavy
@pytest.mark.full_rebuild
def test_durable_history(
    import_engine: sa.Engine,
    vendor: StatedSource,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    engine, data = import_engine, instance_profile.data_dir
    with vendor.connection.begin():
        assert vendor.load(organization(CONTRACT), part(CONTRACT, PART, "LM358DR")) == 2
    company = instance_site.one("company", SUPPLIER)
    twin = instance_site.add("company", like=SUPPLIER, name=TWIN_NAMES[0])
    company |= {"name": NAMES[0], "website": WITHDRAWN}
    instance_site.objects["supplier_price_break"][0]["price"] = PRIVATE_PRICE
    _interrupted(engine, instance_profile, caplog, monkeypatch)
    rebuild_all(engine, data)
    owner, duplicate = (_company(instance_profile, pk) for pk in (SUPPLIER, twin["pk"]))
    assert _current(engine, owner, NAME) == (NAMES[0], None)
    assert len(objects(engine)) == OBJECTS + 1
    prior = _projection(engine)
    assert run(instance_profile, caplog).get("claim_count") == 0
    assert _projection(engine) == prior
    company |= {"name": NAMES[1], "website": ""}
    assert run(instance_profile, caplog)["claim_count"] == 2
    assert _current(engine, owner, NAME) == (NAMES[1], None)
    with engine.begin() as connection:
        _submit(connection, Journal(data), Merge(kn_id=duplicate, survivor=owner), "duplicate")
        # Recompute facts for the survivor before comparing them with a clean projection.
        refresh(connection, Journal(data), registered_contracts(), replace_history=True)
    twin["name"] = TWIN_NAMES[1]
    assert run(instance_profile, caplog)["claim_count"] == 1
    _expected(engine, data, owner, duplicate)
    before, durable = _projection(engine), _durable(tmp_path)
    for _ in range(2):
        rebuild_all(engine, data)
        _expected(engine, data, owner, duplicate)
        assert _projection(engine) == before
        assert _durable(tmp_path) == durable
