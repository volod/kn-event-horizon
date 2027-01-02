"""A repeated book import keeps its domain diagnostic off the operator stream of a real `kn`."""

import json
from pathlib import Path

from kn.i18n import Translator
from kn.i18n.display import with_display_digest
from tests.e2e.support import run_cli


def _import(fixture_zip: Path, source: Path, data_dir: Path, *options: str) -> list[str]:
    command = [*options, "book", "import", str(fixture_zip), "--source", str(source)]
    return [*command, "--data-dir", str(data_dir)]


def test_a_repeated_json_book_import_writes_one_document(
    fixture_zip: Path, source: Path, tmp_path: Path
) -> None:
    arguments = _import(fixture_zip, source, tmp_path / "data", "--json")
    first = run_cli(arguments)
    repeat = run_cli(arguments)
    assert (first["exit_code"], repeat["exit_code"]) == (0, 0)
    assert repeat["stdout"] == ""
    # json.loads refuses any text line before or after the single result object.
    result = json.loads(str(repeat["stderr"]))
    assert result["status"] == "not_modified"
    assert json.loads(str(first["stderr"]))["snapshot_identity"] == result["snapshot_identity"]


def test_a_repeated_human_book_import_prints_only_its_line(
    fixture_zip: Path, source: Path, tmp_path: Path
) -> None:
    data_dir = tmp_path / "data"
    first = run_cli(_import(fixture_zip, source, data_dir, "--json"))
    repeat = run_cli(_import(fixture_zip, source, data_dir))
    assert repeat["exit_code"] == 0
    result = {**json.loads(str(first["stderr"])), "status": "not_modified"}
    line = Translator().text("cli.book_ok", **with_display_digest(result, "snapshot_identity"))
    assert repeat["stderr"] == line + "\n"
