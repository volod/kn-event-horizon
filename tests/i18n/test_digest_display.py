"""Human lines name contracts without digests and abbreviate InvenTree digests; JSON keeps both."""

import json
import logging
import re
import shutil
from pathlib import Path

import pytest

from kn import cli
from kn.i18n.display import DISPLAY_DIGEST_LENGTH, display_digest
from kn.interchange.inventree import command

GOLDENS = Path(__file__).with_name("goldens.json")
ROOT = Path(__file__).resolve().parents[2]
FULL_DIGEST = re.compile(r"[0-9a-f]{64}")
PROBE_DIGEST = "ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d"
CAPTURE_DIGEST = "30561830107a4ed455668342f0323f54a299699e7ddec8a646c8e75eb8d997e9"
UPGRADE_DIGEST = "30574ce3" + "0" * 56
# The CLI ignores `KN_LOCALE` and the Ukrainian catalog holds no `cli.*` messages, so the `uk`
# runs show that operator lines are the same English text whatever locale the host selects.
LOCALES = ("en", "uk")
RESULTS: dict[str, dict[str, object]] = {
    "inventree_probe": {
        "instance": "example-inventree",
        "url": "https://inventree.example.com:8443",
        "version": "1.7.6",
        "api_version": "570",
        "digest": PROBE_DIGEST,
        "profile": "api-570",
        "target_version": "1.7.6",
        "target_api_version": "570",
        "schema_allows": ["read", "write"],
        "status": "matched",
        "classification": None,
        "compared_with": None,
        "changes": [],
    },
    "inventree_captured": {
        "instance": "example-inventree",
        "version": "1.7.6",
        "api_version": "570",
        "digest": CAPTURE_DIGEST,
        "run_id": "run",
        "path": "interchange/inventree/schemas/570/snapshot.json",
        "status": "unchanged",
        "classification": None,
        "compared_with": None,
        "changes": [],
    },
    "inventree_upgrade": {
        "release": "v2.1.0",
        "version": "1.7.6",
        "api_version": "570",
        "digest": UPGRADE_DIGEST,
        "status": "compatible",
        "token_format": "v2",
        "suite": {"passed": True, "failures": []},
        "promotion": "allowed",
        "path": "report.json",
        "changes": [],
    },
}
ARGUMENTS = {
    "inventree_probe": ["inventree", "probe", "--instance", "example-inventree"],
    "inventree_captured": ["inventree", "schema", "capture", "--instance", "example-inventree"],
    "inventree_upgrade": ["inventree", "upgrade-check", "--release", "v2.1.0"],
}


def _main(caplog: pytest.LogCaptureFixture, arguments: list[str]) -> tuple[int, str]:
    caplog.set_level(logging.INFO, logger="kn.operator")
    caplog.clear()
    status = cli.main(arguments)
    return status, caplog.records[-1].message


def test_display_digest_is_the_first_twelve_hex_characters() -> None:
    assert DISPLAY_DIGEST_LENGTH == 12
    assert display_digest(PROBE_DIGEST) == "ca276b5dae77"


@pytest.mark.parametrize(
    "value",
    [PROBE_DIGEST[:12], PROBE_DIGEST.upper(), PROBE_DIGEST + "0", "", None, "g" * 64],
)
def test_display_digest_refuses_a_non_digest(value: object) -> None:
    with pytest.raises(ValueError, match="full lowercase SHA-256 digest"):
        display_digest(value)


@pytest.mark.parametrize("locale", LOCALES)
def test_contract_lines_carry_no_digest_and_json_keeps_it(
    locale: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("KN_LOCALE", locale)
    status, human = _main(caplog, ["contract", "lint"])
    assert status == 0 and human
    assert FULL_DIGEST.search(human) is None
    status, machine = _main(caplog, ["--json", "contract", "lint"])
    contracts = json.loads(machine)["contracts"]
    assert status == 0 and all(FULL_DIGEST.fullmatch(item["digest"]) for item in contracts)
    assert human.splitlines() == [
        f"Contract {item['contract_id']} {item['version']}" for item in contracts
    ]


def test_a_contract_edit_does_not_change_its_human_line(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = tmp_path / "source-catalogue.odcs.json"
    shutil.copy(ROOT / "contracts/core/system/source-catalogue.odcs.json", source)
    before = [
        _main(caplog, [*options, "contract", "lint", str(source)]) for options in ([], ["--json"])
    ]
    data = json.loads(source.read_text(encoding="utf-8"))
    data["name"] += " edited"
    source.write_text(json.dumps(data), encoding="utf-8")
    after = [
        _main(caplog, [*options, "contract", "lint", str(source)]) for options in ([], ["--json"])
    ]
    assert before[0] == after[0] == (0, "Contract kn.system.source_catalogue 1.0.0")
    digests = [json.loads(machine)["digest"] for _status, machine in (before[1], after[1])]
    assert digests[0] != digests[1] and all(FULL_DIGEST.fullmatch(item) for item in digests)


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("key", sorted(RESULTS))
def test_inventree_lines_show_a_prefix_and_json_keeps_the_digest(
    key: str, locale: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    expected = json.loads(GOLDENS.read_text(encoding="ascii"))[key]
    monkeypatch.setenv("KN_LOCALE", locale)
    monkeypatch.setattr(cli, "inventree_operation", lambda _args: RESULTS[key])
    status, human = _main(caplog, ARGUMENTS[key])
    assert (status, human) == (0, expected)
    digest = str(RESULTS[key]["digest"])
    assert FULL_DIGEST.search(human) is None
    assert re.findall(r"Digest ([0-9a-f]+)\.", human) == [digest[:DISPLAY_DIGEST_LENGTH]]
    status, machine = _main(caplog, ["--json", *ARGUMENTS[key]])
    assert (status, json.loads(machine)["digest"]) == (0, digest)


def test_a_displayed_prefix_is_refused_as_profile_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    profiles = tmp_path / "interchange/inventree/profiles"
    profiles.mkdir(parents=True)
    tracked = (ROOT / "interchange/inventree/profiles/api-570.yaml").read_text(encoding="ascii")
    full = FULL_DIGEST.search(tracked)
    assert full is not None
    shown = display_digest(full.group())
    (profiles / "api-570.yaml").write_text(tracked.replace(full.group(), shown), encoding="ascii")
    monkeypatch.setattr(command, "discover_project_root", lambda: tmp_path)
    status, machine = _main(caplog, ["--json", "inventree", "profile", "api-570"])
    error = json.loads(machine)["error"]
    assert (status, error["code"], error["path"]) == (1, "E_CONTRACT", "$/schema_digest")
