"""The classifier over edited copies of the reviewed target snapshot.

`cases` are the API changes that InvenTree documents
(docs/design/integrations/inventree.md#diff-classifier-fixtures), each with its own small profile.
`planted` are changes of the target that the checked-in profile must notice.
"""

import json

import pytest

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import AdapterProfile
from tests.interchange.inventree.snapshot_edits import (
    ROOT,
    Json,
    edited,
    target,
    target_profile,
)

CHANGES = json.loads(
    (ROOT / "tests" / "fixtures" / "inventree" / "schema-changes.json").read_text(encoding="ascii")
)


def _name(case: Json) -> str:
    return str(case["name"])


@pytest.mark.parametrize("case", CHANGES["cases"], ids=_name)
def test_a_documented_change_has_its_declared_class(case: Json) -> None:
    profile = AdapterProfile.model_validate({"operations": case["maps"]})
    report = diff_schemas(edited(case["before"]), edited(case["after"]), profile)
    assert [[item.key, item.change] for item in report.changes] == case["changes"]
    assert report.classification == case["classification"]


@pytest.mark.parametrize("case", CHANGES["planted"], ids=_name)
def test_the_target_profile_notices_a_planted_change(case: Json) -> None:
    after = edited(case["after"])
    assert after.digest != target().digest
    report = diff_schemas(target(), after, target_profile())
    assert [[item.key, item.change] for item in report.changes] == case["changes"]
    assert report.classification == case["classification"]
