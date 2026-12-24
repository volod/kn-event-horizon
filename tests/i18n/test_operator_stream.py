"""The stderr stream of an in-process `kn`: operator lines, levels and structured diagnostics."""

import json
import logging
from argparse import Namespace
from collections.abc import Callable
from dataclasses import asdict

import pytest

from kn import cli
from kn.i18n import Translator
from kn.i18n.stream import LEVEL_VARIABLE, OPERATOR_LOGGER, StreamFormatter
from kn.metadata import project_info

DOMAIN = "kn.interchange.inventree.imports.classify_rows"
WARNING_TEXT = "reviewed crosswalk 'Parts/Old' of fixture names no listed category"
RunCommand = Callable[[Namespace, Translator], dict[str, object]]


@pytest.fixture
def real_run() -> RunCommand:
    return cli._run


def _state() -> tuple[list[logging.Handler], int, int]:
    root = logging.getLogger()
    levels = logging.getLogger("kn").level, logging.getLogger(OPERATOR_LOGGER).level
    return list(root.handlers), *levels


def _warns_then(run: RunCommand) -> RunCommand:
    def warned(args: Namespace, translator: Translator) -> dict[str, object]:
        logging.getLogger(DOMAIN).warning("%s", WARNING_TEXT)
        logging.getLogger("sqlalchemy.pool").warning("third-party warning")
        logging.getLogger("kn.books.importer").info("book package %s is unchanged", "0" * 64)
        return run(args, translator)

    return warned


def test_main_restores_logging_after_success_and_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = _state()
    assert cli.main(["--json", "info"]) == 0
    assert json.loads(capsys.readouterr().err)["distribution"] == "kn-event-horizon"
    assert _state() == before
    assert cli.main(["--json", "interchange", "validate", "missing-package.zip"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "E_CONTRACT"
    assert _state() == before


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


def test_an_empty_log_level_counts_as_unset(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], real_run: RunCommand
) -> None:
    monkeypatch.setenv(LEVEL_VARIABLE, " ")
    monkeypatch.setattr(cli, "_run", _warns_then(real_run))
    assert cli.main(["--json", "info"]) == 0
    assert json.loads(capsys.readouterr().err)["distribution"] == "kn-event-horizon"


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


@pytest.mark.parametrize("value", ["WARNING", "warn"])
def test_a_chosen_warning_level_shows_structured_records_before_the_line(
    value: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    real_run: RunCommand,
) -> None:
    monkeypatch.setenv(LEVEL_VARIABLE, value)
    monkeypatch.setattr(cli, "_run", _warns_then(real_run))
    assert cli.main(["info"]) == 0
    *records, line = capsys.readouterr().err.splitlines()
    assert line.startswith("Project: kn-event-horizon ")
    parsed = [json.loads(record) for record in records]
    assert [(item["level"], item["logger"]) for item in parsed] == [
        ("WARNING", DOMAIN),
        ("WARNING", "sqlalchemy.pool"),
    ]
    assert parsed[0]["message"] == WARNING_TEXT


def test_a_chosen_level_lowers_only_kn_loggers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], real_run: RunCommand
) -> None:
    enabled: dict[str, bool] = {}

    def probe(args: Namespace, translator: Translator) -> dict[str, object]:
        for name in ("kn.books.importer", "sqlalchemy.engine", "httpx"):
            enabled[name] = logging.getLogger(name).isEnabledFor(logging.DEBUG)
        return real_run(args, translator)

    monkeypatch.setenv(LEVEL_VARIABLE, "debug")
    monkeypatch.setattr(cli, "_run", probe)
    assert cli.main(["--json", "info"]) == 0
    assert enabled == {"kn.books.importer": True, "sqlalchemy.engine": False, "httpx": False}
    assert (
        json.loads(capsys.readouterr().err.splitlines()[-1])["distribution"] == "kn-event-horizon"
    )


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


def test_an_operator_record_prints_its_own_text() -> None:
    record = logging.LogRecord(OPERATOR_LOGGER, logging.INFO, __file__, 1, "%s", ("Done.",), None)
    assert StreamFormatter().format(record) == "Done."


def _never_runs(_args: Namespace, _translator: Translator) -> dict[str, object]:
    raise AssertionError("the command ran despite an unknown LOG_LEVEL")
