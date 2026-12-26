"""A decision about package values survives a rebuild after a later correction."""

from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.interchange.import_read import seal_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.review.facts import refresh
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.test_interchange_import import _OTHER, _organization, _package_paths
from tests.integration.test_package_corrections import (
    DATES,
    NAMES,
    _current_name,
    _rebuilds_give,
    _rows,
)
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.builders import ORG
from tests.interchange.supply_package import PRODUCER


@pytest.mark.parametrize("dates", [(1, 2, 0), (0, 1, 2)])
def test_a_decision_survives_a_correction_dated_before_the_reviewed_packages(
    seeded_connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    dates: tuple[int, ...],
) -> None:
    connection = seeded_connection
    data = _package_paths(monkeypatch, tmp_path)
    paths = [
        _package(tmp_path, kn_id, name, DATES[date])
        for kn_id, name, date in zip((ORG, _OTHER, ORG), NAMES, dates, strict=True)
    ]
    for path in paths[:2]:
        import_package(path, data, connection=connection, producer=PRODUCER)
    _accept(connection, data, NAMES[1])
    import_package(paths[2], data, connection=connection, producer=PRODUCER)
    assert _current_name(connection) == NAMES[1]
    _rebuilds_give(connection, data, _rows(connection))


def _package(folder: Path, kn_id: str, name: str, as_of: str) -> Path:
    """One of two records with one identifier, so both resolve to one object."""
    path = folder / f"{name}.zip"
    record = _organization(kn_id, name)
    record["identity_attributes"] = _organization(kn_id, NAMES[0])["identity_attributes"]
    path.write_bytes(
        seal_package(
            (record,),
            load(discover_project_root()),
            producer="other-host",
            as_of=as_of,
            rights="permitted",
        )
    )
    return path


def _accept(connection: Connection, data: Path, name: str) -> None:
    resolver = ContractResolver.registered(registered_contracts())
    found = items(connection, resolver, Journal(data)).values()
    (item,) = (value for value in found if len(value.candidates) == 2)
    (chosen,) = (
        claim.key
        for claim in claims(connection, evidence_tables())
        if isinstance(claim.value, TextValue) and claim.value.text == name
    )
    review = request(item, chosen)
    submit(
        connection, data, "fixture", resolver, review, lambda: ACTOR, lambda: review.performed_at
    )
    refresh(connection, Journal(data), registered_contracts())
