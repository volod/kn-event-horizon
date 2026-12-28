"""A SHA-256 key of the retired scheme is refused by name wherever KN reads a key.

Nothing maps such a key to its successor, so every reader must stop and name the form it expects.
"""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from kn.cli import main
from kn.identity.journal import Journal as IdentityJournal
from kn.interchange.errors import InterchangeError
from kn.interchange.import_read import open_package
from kn.interchange.load import load
from kn.interchange.sync.journal import Journal as ExchangeJournal
from kn.keys.forms import KeyFormError
from kn.review.journal import Journal as DecisionJournal
from tests.interchange.builders import CLAIM as PACKAGE_CLAIM
from tests.interchange.builders import FETCHED, examples
from tests.interchange.ledger_fixture import COUNTERPART, claim
from tests.interchange.test_package_import import _sealed
from tests.interchange.test_sync_journal import _binding, _session
from tests.review.test_queue import CLAIM, ITEM, decision

ROOT = Path(__file__).resolve().parents[2]
RETIRED = "a" * 64


def _decisions(data: Path) -> tuple[Path, str, Callable[[], object]]:
    journal = DecisionJournal(data, "fixture")
    journal.append(decision())
    return journal.path, CLAIM, journal.read


def _items(data: Path) -> tuple[Path, str, Callable[[], object]]:
    path, _, read = _decisions(data)
    return path, ITEM, read


def _exchange(data: Path) -> tuple[Path, str, Callable[[], object]]:
    _session(data).bind(_binding("11", "a1"))
    journal = ExchangeJournal(data, COUNTERPART)
    return journal.path, claim("a1").claim_key, journal.read


def _identity(data: Path) -> tuple[Path, str, Callable[[], object]]:
    journal = IdentityJournal(data)
    journal.path.parent.mkdir()
    content = (ROOT / "tests/identity/data/tracking-v1.jsonl").read_text("ascii")
    journal.path.write_text(content, encoding="ascii")
    fetch = next(
        event["payload"]["fetch_id"]
        for event in map(json.loads, content.splitlines())
        if "fetch_id" in event["payload"]
    )
    return journal.path, fetch, journal.read


@pytest.mark.parametrize("source", [_decisions, _items, _exchange, _identity])
def test_a_journal_with_a_retired_key_is_refused_by_name(
    source: Callable[[Path], tuple[Path, str, Callable[[], object]]], tmp_path: Path
) -> None:
    path, key, read = source(tmp_path)
    assert read()
    content = path.read_text(encoding="ascii")
    assert key in content
    retired = content.replace(key, RETIRED)
    path.write_text(retired, encoding="ascii")
    with pytest.raises(KeyFormError, match=r"key\.form: use the text form of") as refused:
        read()
    assert RETIRED not in str(refused.value)
    assert path.read_text(encoding="ascii") == retired


def test_a_package_with_a_retired_claim_key_is_refused_by_name() -> None:
    contract = load(ROOT)
    record = examples(contract)["object-manufacturer-part.json"][1]
    assert open_package(_sealed(record), contract).records
    retired = json.loads(json.dumps(record).replace(PACKAGE_CLAIM, RETIRED))
    with pytest.raises(InterchangeError) as refused:
        open_package(_sealed(retired), contract)
    assert {item.rule for item in refused.value.diagnostics} == {"key.form"}


def test_a_review_command_with_a_retired_item_key_names_the_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    arguments = ["--json", "review", "decide", "--domain", "fixture", "--item", RETIRED]
    arguments += ["--request-id", "r1", "--outcome", "accept", "--performed-at", FETCHED]
    arguments += ["--reason", "Checked", "--evidence", "fixture"]
    assert main(arguments) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert error["code"] == "E_KEY_FORM"
    assert "reviewitem" in error["hint"] and RETIRED not in error["hint"]


KN = "kn:019b76da-a800-7000-8000-0000000000a4"
DETAILS = ("--request-id", "r1", "--performed-at", FETCHED, "--reason", "Checked")


@pytest.mark.parametrize(
    "arguments",
    [
        ("identity", "show", RETIRED),
        ("identity", "resolve", RETIRED),
        ("identity", "history", RETIRED),
        ("lineage", RETIRED),
        ("lineage", "kn:" + RETIRED),
    ],
)
def test_a_lookup_by_a_retired_key_names_the_form(
    arguments: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert main(["--json", *arguments]) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert (error["code"], error["hint"]) == ("E_KEY_FORM", "use the text form of a KN ID")


@pytest.mark.parametrize(
    "arguments",
    [
        ("retire", RETIRED),
        ("restore", RETIRED),
        ("merge", KN, RETIRED),
        ("merge", RETIRED, KN),
        ("split", RETIRED, KN),
        ("split", KN, RETIRED),
        ("split", KN, KN, "--assign", f"{RETIRED}={RETIRED}"),
        ("reclassify", RETIRED, "part", "--anchor-source", "s", "--anchor-key", "k"),
    ],
)
def test_an_identity_change_with_a_retired_key_names_the_form(
    arguments: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert main(["--json", "identity", *arguments, *DETAILS, "--evidence", "fixture"]) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert error["code"] == "E_KEY_FORM"
    assert RETIRED not in error["hint"]


def test_a_review_selection_of_a_retired_key_names_the_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    arguments = ["--json", "review", "decide", "--domain", "fixture", "--item", ITEM]
    arguments += ["--select", RETIRED, "--outcome", "accept", *DETAILS, "--evidence", "fixture"]
    assert main(arguments) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert error["code"] == "E_KEY_FORM" and "claim key" in error["hint"]
