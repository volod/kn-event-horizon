"""What imports say about the role flags of a company, for the plan that may set one."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.interchange.inventree.export.current import Known, read_known
from kn.interchange.ledger.model import Binding
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import write
from tests.organization_roles import DISTRIBUTOR, MANUFACTURER, ROLE

MAKER = 1

type Runner = Callable[..., dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _company(profile: ProfileFile) -> Binding:
    return next(
        row
        for row in current_ledger(profile).bindings
        if (row.resource, row.counterpart_key) == ("company", str(MAKER))
    )


def _known(engine: sa.Engine, profile: ProfileFile) -> Known:
    return read_known(engine, profile.data_dir, INSTANCE, "internal", SOURCE)


def _role(known: Known, kn_id: str) -> list[object]:
    (company,) = (item for item in known.snapshot.objects if item.kn_id == kn_id)
    return [item.value for item in company.readings if item.field_id == ROLE and item.has_value]


def test_a_plan_knows_a_role_that_an_import_read_and_the_owner_removed(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    company = instance_site.one("company", MAKER)
    company.update(is_manufacturer=True, is_supplier=False)
    imported()
    kn_id = _company(instance_profile).kn_id
    assert kn_id is not None
    assert _role(_known(import_engine, instance_profile), kn_id) == [MANUFACTURER]
    company["is_manufacturer"] = False
    imported()
    known = _known(import_engine, instance_profile)
    assert _role(known, kn_id) == []
    assert known.stated_roles[kn_id] == {MANUFACTURER}
    other = read_known(import_engine, instance_profile.data_dir, INSTANCE, "internal", "a:other")
    assert other.stated_roles == {}


def test_flags_that_kn_set_for_parts_never_become_a_role(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    company = instance_site.one("company", MAKER)
    company.update(is_manufacturer=False, is_supplier=False)
    imported()
    binding = _company(instance_profile)
    both = [MANUFACTURER, DISTRIBUTOR]
    write(instance_profile, binding, ROLE, both, datetime.now(UTC))
    company.update(is_manufacturer=True, is_supplier=True)
    assert imported()["exchange"]["echoes"] == len(both)
    stated = [
        row["value_text"]
        for row in claims(import_engine)
        if (row["kn_id"], row["field_id"]) == (binding.kn_id, ROLE)
    ]
    assert [value for value in stated if value is not None] == []
    known = _known(import_engine, instance_profile)
    assert binding.kn_id not in known.stated_roles and _role(known, binding.kn_id) == []
