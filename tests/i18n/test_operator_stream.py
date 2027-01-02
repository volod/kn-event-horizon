"""The stderr stream of an in-process `kn`: operator lines, levels and structured diagnostics."""

import json
import logging
from argparse import Namespace
from collections.abc import Callable
from dataclasses import asdict

import pytest

from kn import cli
from kn.i18n import Translator
from kn.i18n.stream import LEVEL_VARIABLE, StreamFormatter
from kn.metadata import project_info

DOMAIN = "kn.interchange.inventree.imports.classify_rows"
WARNING_TEXT = "reviewed crosswalk 'Parts/Old' of fixture names no listed category"
RunCommand = Callable[[Namespace, Translator], dict[str, object]]


@pytest.fixture
def real_run() -> RunCommand:
    return cli._run


def _warns_then(run: RunCommand) -> RunCommand:
    def warned(args: Namespace, translator: Translator) -> dict[str, object]:
        logging.getLogger(DOMAIN).warning("%s", WARNING_TEXT)
        logging.getLogger("sqlalchemy.pool").warning("third-party warning")
        logging.getLogger("kn.books.importer").info("book package %s is unchanged", "0" * 64)
        return run(args, translator)

    return warned


@pytest.mark.parametrize("value", ["LOUD", "15", "info verbose", "trace", "NOTSET"])
def test_an_unknown_log_level_is_refused(
    value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(LEVEL_VARIABLE, value)
    monkeypatch.setattr(cli, "_run", _never_runs)
    assert cli.main(["--json", "info"]) == 1
    assert json.loads(capsys.readouterr().err) == {"error": {"code": "E_INPUT"}}
    assert cli.main(["info"]) == 1
    assert capsys.readouterr().err == Translator().text("cli.log_level_error") + "\n"


def test_json_hides_domain_records_at_the_default_level(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], real_run: RunCommand
) -> None:
    monkeypatch.setattr(cli, "_run", _warns_then(real_run))
    assert cli.main(["--json", "info"]) == 0
    assert json.loads(capsys.readouterr().err)["distribution"] == "kn-event-horizon"


def test_a_human_run_prints_only_operator_lines_by_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], real_run: RunCommand
) -> None:
    monkeypatch.setattr(cli, "_run", _warns_then(real_run))
    assert cli.main(["info"]) == 0
    line = Translator().text("cli.info", **asdict(project_info()))
    assert capsys.readouterr().err.splitlines() == [line]


def test_a_diagnostic_record_is_ascii_json_without_exception_text() -> None:
    try:
        raise ValueError("postgresql://user:secret@host/db")
    except ValueError as error:
        record = logging.LogRecord(
            "kn.engine",
            logging.ERROR,
            __file__,
            1,
            "caf\u00e9 %s",
            ("x",),
            (ValueError, error, None),
        )
    formatted = StreamFormatter().format(record)
    assert formatted.isascii()
    assert "secret" not in formatted
    entry = json.loads(formatted)
    assert entry["message"] == "caf\u00e9 x"
    assert entry["exception"] == "ValueError"


def _never_runs(_args: Namespace, _translator: Translator) -> dict[str, object]:
    raise AssertionError("the command ran despite an unknown LOG_LEVEL")
