"""Object values of a package name package objects, which another producer calls by its own IDs."""

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from kn.identity.model import SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange.errors import InterchangeError
from kn.interchange.import_load import Planned, plan_import
from kn.interchange.import_read import open_package
from kn.interchange.import_references import CYCLE
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.package_records import object_source
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import (
    FETCHED,
    OFFER,
    ORG,
    OTHER_PART,
    PART,
    SUCCESSOR,
    SUPPLIER,
    VARIANT,
    attribute,
    examples,
    stated,
)
from tests.interchange.sealing import seal_package
from tests.sample_keys import archive_id

CONTRACT = load(discover_project_root())
OTHER = "other-host"


def _record(name: str, *fields: dict[str, Any]) -> dict[str, Any]:
    return {**examples(CONTRACT)[name][1], "fields": list(fields)}


def _part(*fields: dict[str, Any]) -> dict[str, Any]:
    return _record("object-manufacturer-part.json", *fields)


def _manufacturer(kn_id: str = ORG) -> dict[str, Any]:
    return stated("part.manufacturer", "added", value=kn_id)


def _sealed(*records: dict[str, Any]) -> bytes:
    return seal_package(records, CONTRACT, producer=OTHER, as_of=FETCHED)


def _planned(*records: dict[str, Any], same: bool = False, inactive: str = "") -> Planned:
    return plan_import(
        open_package(_sealed(*records), CONTRACT),
        CONTRACT,
        load_profiles(discover_project_root()),
        package_producer=OTHER,
        same_producer=same,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset({inactive} - {""}),
        known=lambda *_: False,
        waits=lambda *_: False,
    )


def _named(planned: Planned) -> list[tuple[str, SourceKey]]:
    groups = (*planned.objects, *planned.others)
    return [
        (item.field_id, item.record) for _, rows in groups for row in rows for item in row.objects
    ]


def test_an_object_value_of_another_producer_names_the_record_of_that_object() -> None:
    substitute = examples(CONTRACT)["relation-substitute.json"][1]
    package_code = stated("part.package_code", "added", value="SOIC-8")
    records = _part(_manufacturer(), package_code), substitute
    assert sorted(_named(_planned(*records)), key=lambda item: item[0]) == [
        ("part.manufacturer", object_source(OTHER, ORG)),
        ("substitute.source_part", object_source(OTHER, PART)),
        ("substitute.target_part", object_source(OTHER, OTHER_PART)),
    ]
    # The IDs of this instance's own package are local already.
    assert _named(_planned(*records, same=True)) == []


def test_a_named_object_without_a_stated_field_still_gets_an_identity() -> None:
    organization = _record("object-organization.json")
    records = _part(_manufacturer()), organization
    ((profile, observation),) = _planned(*records).identities
    assert profile.entity_class == "core.organization"
    assert observation.record == object_source(OTHER, ORG)
    assert _planned(*records, inactive=ORG).identities == ()
    assert _planned(*records, same=True).identities == ()
    # One that states a field gets its identity with that field, and one that nothing names gets none.
    named = _record(
        "object-organization.json", stated("organization.name", "added", value="Example")
    )
    assert _planned(_part(_manufacturer()), named).identities == ()
    assert _planned(organization).identities == ()


def test_a_listed_subject_gets_an_identity_only_for_an_observation_that_loads() -> None:
    offer = _record("object-supplier-offer.json")
    stock = _record("observation-stock.json", stated("stock.quantity", "added", value=40))
    ((profile, observation),) = _planned(offer, stock).identities
    assert profile.entity_class == "core.supplier_offer"
    assert observation.record == object_source(OTHER, OFFER)
    assert _planned(offer, {**stock, "fields": []}).identities == ()
    assert _planned(offer, stock, inactive=OFFER).identities == ()
    # The objects of this instance's own package are minted with their KN IDs.
    assert _planned(offer, stock, same=True).identities == ()


def _naming(name: str, kn_id: str, field_id: str, target: str) -> dict[str, Any]:
    """An example without a field, whose identity attribute names `target`."""
    record = deepcopy(_record(name)) | {"kn_id": kn_id}
    for item in record["identity_attributes"]:
        if item["field_id"] == field_id:
            item["original"] = item["normalized"] = target
    return record


def test_each_object_of_a_chain_of_names_gets_an_identity() -> None:
    offer = _record("object-supplier-offer.json", stated("offer.sku", "added", value="296-1"))
    named = attribute(CONTRACT, "core.supplier_offer", "offer.variant", VARIANT)
    offer["identity_attributes"] = [*offer["identity_attributes"], named]
    supplier = _naming("object-organization.json", SUPPLIER, "", "")
    other = _naming("object-organization.json", SUCCESSOR, "", "")
    records = (
        offer,
        _record("object-orderable-variant.json"),
        _part(),
        _record("object-organization.json"),
        supplier,
        other,
    )
    planned = _planned(*records)
    # Nothing names the last organization.
    found = {item.record for _, item in planned.identities}
    assert found == {object_source(OTHER, kn_id) for kn_id in (VARIANT, PART, ORG, SUPPLIER)}
    ((_, (row,)),) = planned.objects
    assert {item.named for item in row.observation.attributes} == {
        None,
        object_source(OTHER, SUPPLIER),
        object_source(OTHER, VARIANT),
    }
    own = _planned(*records, same=True)
    assert own.identities == ()
    ((_, (row,)),) = own.objects
    assert {item.named for item in row.observation.attributes} == {None}


UNKNOWN = ("reference", "name an object of this package or of an earlier import")
OTHER_CLASS = ("reference", "use the class of the object with this kn identifier")


@pytest.mark.parametrize("local", [OTHER, "this-host"])
def test_an_unknown_object_is_refused_before_any_write(
    local: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive, data = tmp_path / "archive", tmp_path / "data"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    substitute = examples(CONTRACT)["relation-substitute.json"][1]
    stock = _record("observation-stock.json", stated("stock.quantity", "added", value=40))
    kind = {**substitute, "fields": [stated("substitute.kind", "added", value="drop_in")]}
    # An organization under the KN ID that the stock names as an offer.
    organization = {**_record("object-organization.json"), "kn_id": OFFER}
    path = tmp_path / "package.zip"
    maker = _record("object-organization.json")
    for records, unknown, location, reason in (
        ((_part(_manufacturer()),), ORG, ("fields",), UNKNOWN),
        ((_part(), maker, substitute), OTHER_PART, ("fields",), UNKNOWN),
        ((kind,), PART, ("source_kn_id",), UNKNOWN),
        ((stock,), OFFER, ("subject_kn_id",), UNKNOWN),
        # A later reader could know a field that this one leaves out.
        (({**stock, "fields": []},), OFFER, ("subject_kn_id",), UNKNOWN),
        ((organization, stock), OFFER, ("subject_class",), OTHER_CLASS),
    ):
        path.write_bytes(_sealed(*records))
        with pytest.raises(InterchangeError) as refused:
            import_package(path, data, producer=local)
        found = refused.value
        assert (found.location, (found.rule, found.hint)) == (location, reason)
        assert unknown not in str(found)
        assert not archive.exists() and not data.exists()


def test_a_name_without_a_first_object_is_refused_before_any_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive, data = tmp_path / "archive", tmp_path / "data"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))

    def part(kn_id: str, target: str) -> dict[str, Any]:
        return _naming("object-manufacturer-part.json", kn_id, "part.manufacturer", target)

    path = tmp_path / "package.zip"
    for records, reason in (
        ((_part(),), UNKNOWN[1]),
        ((part(PART, PART),), CYCLE),
        ((part(PART, OTHER_PART), part(OTHER_PART, PART)), CYCLE),
    ):
        path.write_bytes(_sealed(*records))
        with pytest.raises(InterchangeError) as refused:
            import_package(path, data, producer="this-host")
        found = refused.value
        assert (found.location, found.rule) == (("identity_attributes",), "reference")
        assert found.hint == reason
        assert not any(kn_id in str(found) for kn_id in (ORG, PART, OTHER_PART))
        assert not archive.exists() and not data.exists()
