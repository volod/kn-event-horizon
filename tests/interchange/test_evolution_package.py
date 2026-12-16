"""Upgrade chain, extension round trip, newer-major refusal, and older export."""

import json
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import parse_json
from kn.contracts.model import canonical
from kn.interchange.errors import InterchangeError
from kn.interchange.evolution.chain import load_chain
from kn.interchange.evolution.model import ContractView, UpgradeChain
from kn.interchange.evolution.package import export_version, read_package
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION
from kn.quality.project_root import discover_project_root

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "interchange" / "evolution"


def test_current_package_reads_through_the_chain_unchanged() -> None:
    root = discover_project_root()
    chain = load_chain(root / "contracts" / "interchange" / "upgrades" / "chain.json")
    assert chain.current == CONTRACT_VERSION
    assert chain.steps == ()
    raw = (_FIXTURES / "package-0.1.0.json").read_bytes()
    read = read_package(
        parse_json(raw.decode("ascii")),
        reader=CONTRACT_VERSION,
        chain=chain,
        known_fields=set(load(root).fields_by_id),
    )
    assert canonical(read.document).encode("ascii") + b"\n" == raw
    assert read.extensions == ()


def test_fixture_version_upgrades_to_the_direct_serialization() -> None:
    chain = load_chain(_FIXTURES / "chain.json")
    source = parse_json((_FIXTURES / "package-0.0.1.json").read_text(encoding="ascii"))
    read = read_package(source, reader=CONTRACT_VERSION, chain=chain, known_fields=_known())
    direct = (_FIXTURES / "package-0.1.0.json").read_bytes()
    assert canonical(read.document).encode("ascii") + b"\n" == direct
    assert source["records"][0]["fields"][0]["field_id"] == "part.mpn_code"


def test_unknown_newer_minor_fields_round_trip() -> None:
    raw = (_FIXTURES / "package-0.2.0.json").read_bytes()
    read = read_package(
        parse_json(raw.decode("ascii")),
        reader=CONTRACT_VERSION,
        chain=_production_chain(),
        known_fields=_known(),
    )
    assert canonical(read.document).encode("ascii") + b"\n" == raw
    assert read.extensions == ("custom.future_note",)


def test_newer_major_is_refused_without_echoing_the_version(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    document = parse_json((_FIXTURES / "package-1.0.0.json").read_text(encoding="ascii"))
    with pytest.raises(InterchangeError) as error:
        read_package(
            document, reader=CONTRACT_VERSION, chain=_production_chain(), known_fields=_known()
        )
    assert error.value.rule == "version"
    assert error.value.hint == "refuse a newer major version"
    assert "1.0.0" not in str(error.value)
    assert "1.0.0" not in caplog.text


def test_older_version_without_a_step_is_refused() -> None:
    document = parse_json((_FIXTURES / "package-0.0.1.json").read_text(encoding="ascii"))
    with pytest.raises(InterchangeError) as error:
        read_package(
            document, reader=CONTRACT_VERSION, chain=_production_chain(), known_fields=_known()
        )
    assert error.value.hint == "no upgrade step reaches the current version"


def test_unmappable_older_export_is_refused_with_a_loss_report() -> None:
    decision = export_version(
        _package("package-unmappable.json"),
        _target(),
        load_chain(_FIXTURES / "chain.json"),
        load(discover_project_root()),
    )
    assert decision.refused
    assert decision.package is None
    assert decision.loss_report["items"] == [
        {
            "class": "core.manufacturer_part",
            "count": 1,
            "field_id": "physical.weight",
            "kind": "unrepresentable",
            "kn_id": "kn:019b76da-a800-7000-8000-0000000000a4",
            "reason": "field does not map to the target version",
        }
    ]
    assert "LM358" not in json.dumps(decision.loss_report)


def test_mappable_older_export_matches_the_fixture_version() -> None:
    decision = export_version(
        _package("package-0.1.0.json"),
        _target(),
        load_chain(_FIXTURES / "chain.json"),
        load(discover_project_root()),
    )
    assert decision.refused is False
    assert decision.loss_report["items"] == []
    direct = (_FIXTURES / "package-0.0.1.json").read_bytes()
    assert canonical(decision.package).encode("ascii") + b"\n" == direct


def test_a_step_must_advance_a_single_version(tmp_path: Path) -> None:
    path = tmp_path / "chain.json"
    path.write_text(
        '{"current": "0.1.0", "steps": [{"from_version": "0.1.0", "to_version": "0.1.0"}]}',
        encoding="ascii",
    )
    with pytest.raises(ContractError) as error:
        load_chain(path)
    assert error.value.hint == "advance the contract version"


@pytest.mark.parametrize(
    "steps",
    [
        [{"from_version": "0.1.0", "to_version": "0.2.0"}],
        [{"from_version": "0.0.1", "to_version": "0.0.2"}],
        [
            {"from_version": "0.0.2", "to_version": "0.1.0"},
            {"from_version": "0.0.1", "to_version": "0.0.3"},
        ],
    ],
)
def test_every_step_leads_to_the_current_version(
    tmp_path: Path, steps: list[dict[str, str]]
) -> None:
    path = tmp_path / "chain.json"
    path.write_text(json.dumps({"current": "0.1.0", "steps": steps}), encoding="ascii")
    with pytest.raises(ContractError) as error:
        load_chain(path)
    assert error.value.hint == "connect each step to the current version"


def test_a_two_step_chain_upgrades_and_maps_back(tmp_path: Path) -> None:
    from kn.interchange.evolution.chain import map_back, supported, upgrade_document

    path = tmp_path / "chain.json"
    steps = [
        {
            "from_version": "0.1.0",
            "renames": [{"source": "b", "target": "c"}],
            "to_version": "0.2.0",
        },
        {
            "from_version": "0.0.1",
            "renames": [{"source": "a", "target": "b"}],
            "to_version": "0.1.0",
        },
    ]
    path.write_text(json.dumps({"current": "0.2.0", "steps": steps}), encoding="ascii")
    chain = load_chain(path)
    record = {"class": "core.organization", "fields": [{"field_id": "a"}], "kn_id": "k"}
    upgraded = upgrade_document({"contract_version": "0.0.1", "records": [record]}, chain)
    assert upgraded["contract_version"] == "0.2.0"
    assert upgraded["records"][0]["fields"] == [{"field_id": "c"}]
    assert map_back("c", "0.0.1", chain) == "a"
    assert map_back("c", "0.1.0", chain) == "b"
    assert supported(chain, "0.0.1") and not supported(chain, "0.0.2")


def test_a_package_names_its_records() -> None:
    with pytest.raises(ContractError) as error:
        read_package(
            {"contract_version": "0.1.0", "records": [{}]},
            reader=CONTRACT_VERSION,
            chain=_production_chain(),
            known_fields=set(),
        )
    assert error.value.hint == "name the record"


def _package(name: str) -> dict[str, Any]:
    return parse_json((_FIXTURES / name).read_text(encoding="ascii"))


def _target() -> ContractView:
    text = (_FIXTURES / "target-0.0.1.json").read_text(encoding="ascii")
    return ContractView.model_validate_json(text)


def _known() -> set[str]:
    return set(load(discover_project_root()).fields_by_id)


def _production_chain() -> UpgradeChain:
    path = discover_project_root() / "contracts" / "interchange" / "upgrades" / "chain.json"
    return load_chain(path)
