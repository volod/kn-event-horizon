"""An import versions an emptied field by its conditions and lets a first one wait."""

from typing import Any

import pytest

from kn.identity.model import SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange.field_values import field_statement
from kn.interchange.import_identity import waiting_record
from kn.interchange.import_load import plan_import
from kn.interchange.import_read import open_package
from kn.interchange.import_values import field_version
from kn.interchange.package_records import record_source
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import (
    emptied,
    examples,
    stated,
)
from tests.interchange.sealing import seal_package
from tests.interchange.test_emptied_conditions import A, _field, _observation
from tests.interchange.test_interchange_key_independence import (
    AS_OF,
    CONTRACT,
    STOCK,
)
from tests.sample_keys import archive_id


def test_a_field_version_changes_only_for_the_new_form() -> None:
    """A repeated import finds the version that an earlier import of the same claim journaled."""
    spec = CONTRACT.fields_by_id[STOCK]

    def version(field: dict[str, Any]) -> str:
        statement = field_statement(field, spec)
        assert statement is not None
        return field_version(statement, field["provenance"])

    plain, conditioned = _field("emptied"), _field("emptied", conditions=A)
    assert version(plain) != version(conditioned)
    assert version(_field("missing")) != version(_field("missing", conditions=A))
    assert version(stated(STOCK, "added", value=40)) == version(
        stated(STOCK, "added", value=40, conditions=A)
    )


@pytest.mark.parametrize("waits", [True, False])
def test_an_observation_field_that_is_empty_on_first_sight_waits(waits: bool) -> None:
    """The waiting statement has a record of its own, so an earlier value is still current."""
    record = _observation(
        stated("stock.kind", "added", value="on_hand", conditions=A),
        _field("emptied", conditions=A),
    )
    _, organization = examples(CONTRACT)["object-organization.json"]
    organization = {**organization, "fields": [emptied("organization.name")]}
    payload = seal_package([organization, record], CONTRACT, producer="p", as_of=AS_OF)
    planned = plan_import(
        open_package(payload, CONTRACT),
        CONTRACT,
        load_profiles(discover_project_root()),
        package_producer="p",
        same_producer=True,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: False,
        waits=lambda *_: waits,
    )
    source = record_source("p", record)
    kind = SourceKey(source=source.source, key=f"{source.key}#stock.kind")
    quantity = SourceKey(source=source.source, key=f"{source.key}#{STOCK}")
    delivered = {row.delivery.record for _, rows in planned.others for row in rows}
    assert delivered == {kind} | ({waiting_record(quantity)} if waits else set())
    assert waiting_record(quantity) != quantity
    # The facts of an object already agree in both orders, so its empty field is an omission.
    assert planned.objects == ()
