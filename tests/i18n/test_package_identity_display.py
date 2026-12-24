"""SATCOM and book human lines show a 12-character package identity; paths and JSON stay whole."""

import json
import logging
import re
from pathlib import Path

import pytest

from kn import cli
from kn.i18n.display import DISPLAY_DIGEST_LENGTH

GOLDENS = Path(__file__).with_name("goldens.json")
FULL_DIGEST = re.compile(r"[0-9a-f]{64}")
IMPORT_ID = "4f0c2a9e71d35b86c0e9a4127f3d58b6e2c1a09f8d7b6e5c4a3f2e1d0c9b8a76"
BOOK_IDENTITY = "9a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f9"
BOOK_KEY = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
# The SATCOM archive directory is named by the full identity; the path must stay whole.
ARCHIVE = f"/data/satcom-import/{IMPORT_ID}"
STAGING = "/archive/staging/space/satcom/0d4b3f6c2a8e4f1b9c7d5e3a1f0b2c4d"
REPORT = f"/data/book-import/example-book/{BOOK_KEY}/reconciliation.json"
RESULTS: dict[str, tuple[list[str], str, dict[str, object]]] = {
    "satcom_validated": (
        ["space", "satcom", "validate"],
        "satcom_operation",
        {"import_id": IMPORT_ID, "tables": {"bands": 3, "terminals": 2}},
    ),
    "satcom_imported": (
        ["space", "satcom", "import"],
        "satcom_operation",
        {"import_id": IMPORT_ID, "status": "imported", "archive": ARCHIVE},
    ),
    "satcom_already_imported": (
        ["space", "satcom", "import"],
        "satcom_operation",
        {"import_id": IMPORT_ID, "status": "already_imported", "archive": ARCHIVE},
    ),
    "satcom_fetched": (
        ["space", "satcom", "fetch"],
        "satcom_operation",
        {
            "status": "success",
            "run_id": Path(STAGING).name,
            "import_id": IMPORT_ID,
            "staging": STAGING,
        },
    ),
    "satcom_not_modified": (
        ["space", "satcom", "fetch"],
        "satcom_operation",
        {
            "status": "not_modified",
            "run_id": Path(STAGING).name,
            "import_id": IMPORT_ID,
            "staging": STAGING,
        },
    ),
    "book_ok": (
        ["book", "import", "package", "--source", "source.yaml"],
        "import_book_package",
        {
            "import_key": BOOK_KEY,
            "snapshot_identity": BOOK_IDENTITY,
            "status": "success",
            "report": REPORT,
        },
    ),
}
IDENTITY_FIELD = {key: "snapshot_identity" if key == "book_ok" else "import_id" for key in RESULTS}
PATH_FIELDS = {"archive", "staging", "report"}


def _main(caplog: pytest.LogCaptureFixture, arguments: list[str]) -> tuple[int, str]:
    caplog.set_level(logging.INFO, logger="kn.operator")
    caplog.clear()
    status = cli.main(arguments)
    return status, caplog.records[-1].message


def _patch(monkeypatch: pytest.MonkeyPatch, key: str) -> list[str]:
    arguments, operation, result = RESULTS[key]
    monkeypatch.setattr(cli, operation, lambda *_args, **_options: result)
    return arguments


def _shown_identities(human: str, result: dict[str, object]) -> list[str]:
    """Each identity token outside the printed paths, which must appear whole in the line."""
    outside = human
    for field in sorted(PATH_FIELDS & set(result)):
        path = str(result[field])
        assert path in human
        outside = outside.replace(path, "")
    assert FULL_DIGEST.search(outside) is None
    return re.findall(r"(?:SATCOM|snapshot|package) ([0-9a-f]+)\b", outside)


@pytest.mark.parametrize("key", sorted(RESULTS))
def test_package_lines_show_a_prefix_and_json_keeps_the_identity(
    key: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    arguments = _patch(monkeypatch, key)
    result = RESULTS[key][2]
    identity = str(result[IDENTITY_FIELD[key]])
    status, human = _main(caplog, arguments)
    assert (status, human) == (0, json.loads(GOLDENS.read_text(encoding="ascii"))[key])
    assert _shown_identities(human, result) == [identity[:DISPLAY_DIGEST_LENGTH]]
    status, machine = _main(caplog, ["--json", *arguments])
    assert (status, json.loads(machine)) == (0, result)


@pytest.mark.parametrize(
    ("first", "repeat"),
    [("satcom_imported", "satcom_already_imported"), ("satcom_fetched", "satcom_not_modified")],
)
def test_a_repeated_run_shows_the_same_prefix(
    first: str, repeat: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    shown = [
        _shown_identities(_main(caplog, _patch(monkeypatch, key))[1], RESULTS[key][2])
        for key in (first, repeat)
    ]
    assert shown == [[IMPORT_ID[:DISPLAY_DIGEST_LENGTH]]] * 2
