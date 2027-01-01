"""A parameter that KN wrote with its details, and what KN then knows about it from the instance."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from kn.contracts.model import decimal_text
from kn.identity.journal import Journal
from kn.interchange.inventree.export.current import read_known
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    rebuild_all,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, write

CLASS = "core.parameter_observation"
VALUE, KN_VALUE = "parameter.raw_value", "10000"
QUALIFIER, CONDITIONS = "parameter.qualifier", "parameter.conditions"
MIN, TYP, MAX = "parameter.min", "parameter.typ", "parameter.max"
TEMPLATE = "KN Seed Resistance"
NAMED = {"parameter.native_name": TEMPLATE, "parameter.unit": "ohm"}
WRITTEN: dict[str, Any] = {
    QUALIFIER: "absolute_maximum",
    CONDITIONS: {"temperature_k": 298.15, "supply": {"unit": "V", "value": "3.30"}},
    MIN: "9000",
    MAX: "11000",
    "parameter.normalized_unit": "ohm",
}

type Runner = Callable[..., dict[str, Any]]


def exported(
    profile: ProfileFile,
    site: InstanceSite,
    imported: Runner,
    details: Mapping[str, Any] = WRITTEN,
) -> str:
    """KN has written the first parameter with its template and its details, and no import has read it
    yet. Returns the KN ID of its part."""
    parameter = site.one("parameter", 1)
    site.delete("parameter", 1)
    imported()
    rows = current_ledger(profile).bindings
    part = next(row.kn_id for row in rows if (row.resource, row.counterpart_key) == ("part", "1"))
    assert part is not None and parameter["data"] == KN_VALUE
    template = bind(profile, "parameter_template", CLASS, "1", None, series="rating.p1")
    for field_id, value in NAMED.items():
        write(profile, template, field_id, value, datetime.now(UTC))
    binding = bind(profile, "parameter", CLASS, "1", part, series="rating.p1", template_key="1")
    for field_id, value in {VALUE: KN_VALUE, **details}.items():
        write(profile, binding, field_id, value, datetime.now(UTC))
    site.objects["parameter"].insert(0, parameter)
    site.metadata["parameter", 1] = {"fields": dict(details)}
    return part


def stated(engine: sa.Engine, field_id: str) -> list[tuple[Any, str]]:
    """The value and the conditions of each claim that the instance states for a field."""
    found = [
        row for row in claims(engine) if (row["source_id"], row["field_id"]) == (SOURCE, field_id)
    ]
    return [
        (
            row["value_text"] if row["value_number"] is None else decimal_text(row["value_number"]),
            row["conditions_json"],
        )
        for row in sorted(found, key=lambda row: row["recorded_at"])
    ]


def observed(
    engine: sa.Engine, profile: ProfileFile, part: str, name: str = TEMPLATE
) -> dict[str, Any]:
    """The values that KN holds from the instance for the exported parameter, as a plan reads them."""
    known = read_known(engine, profile.data_dir, INSTANCE, "internal", SOURCE)
    found = [
        {item.field_id: item.value for item in entry.readings if item.has_value}
        for entry in known.snapshot.observations
        if entry.subject_kn_id == part
        and any((item.conditions or {}).get("parameter") == name for item in entry.readings)
    ]
    assert len(found) <= 1, "the value and its details are one observation"
    return found[0] if found else {}


def journals(profile: ProfileFile) -> tuple[bytes, bytes]:
    ledger = profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl"
    return Journal(profile.data_dir).path.read_bytes(), ledger.read_bytes()


def repeats(profile: ProfileFile, imported: Runner, runs: int = 1) -> None:
    """Repeated imports add no claim and leave the journals as they are."""
    before = journals(profile)
    for _ in range(runs):
        assert imported()["claim_count"] == 0
    assert journals(profile) == before


def adds_nothing(engine: sa.Engine, profile: ProfileFile, imported: Runner, runs: int = 1) -> None:
    """Repeated imports and a rebuild keep the whole history of the claims and the journals."""
    expected, before = signature(engine), journals(profile)
    repeats(profile, imported, runs)
    rebuild_all(engine, profile.data_dir)
    assert signature(engine) == expected
    assert journals(profile) == before
