"""KN writes nothing to a price break or a parameter that its owner moved elsewhere."""

from typing import Any

import pytest

from kn.interchange.inventree.export.model import MOVED
from tests.interchange.inventree.test_gone_observations import (
    BREAK,
    BREAKS,
    PARAMETER,
    PARAMETERS,
    TEMPLATES,
    _bindings,
    _blocked,
    _known_here,
)
from tests.interchange.inventree.test_stale_edits import Owner, owner

__all__ = ["owner"]


@pytest.mark.parametrize(
    ("resource", "endpoint", "moved"),
    [
        (BREAK, BREAKS, {"part": 99}),
        (PARAMETER, PARAMETERS, {"model_id": 99}),
        (PARAMETER, PARAMETERS, {"template": 99}),
        (PARAMETER, PARAMETERS, {"model_type": "stock.stockitem"}),
    ],
    ids=["offer", "object", "template", "type"],
)
@pytest.mark.parametrize("planned", [False, True], ids=["before-plan", "after-plan"])
def test_a_moved_observation_keeps_what_its_owner_made_of_it(
    owner: Owner,
    resource: str,
    endpoint: str,
    moved: dict[str, Any],
    planned: bool,
) -> None:
    owner.apply(owner.plan(_known_here()))
    newer = _known_here("0.55", "6")
    plan = owner.plan(newer)
    row = owner.row(endpoint)
    kept = {name: row[name] for name in moved}
    row.update(moved)
    expected = dict(row)
    if not planned:
        plan = owner.plan(newer)
        assert _blocked(plan) == {resource: MOVED}
    result = owner.apply(plan)
    assert {item.resource for item in result.changed} == ({resource} if planned else set())
    assert owner.site.created(endpoint) == [expected]
    # Back at its place it gets the value of KN.
    row.update(kept)
    owner.apply(owner.plan(newer))
    assert (owner.row(BREAKS)["price"], owner.row(PARAMETERS)["data"]) == ("0.55", "6")


def test_an_apply_records_the_template_that_it_gives_to_a_parameter(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    (parameter,), (price,) = _bindings(owner, PARAMETER), _bindings(owner, BREAK)
    assert parameter.template_key == str(owner.row(TEMPLATES)["pk"])
    assert price.template_key is None
