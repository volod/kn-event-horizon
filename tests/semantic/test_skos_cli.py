"""The export command follows English CLI and stable machine error conventions."""

import json
import logging
from pathlib import Path

import pytest
from rdflib import Graph
from rdflib.namespace import SKOS

from kn import cli
from kn.i18n import Translator
from kn.semantic.skos import term_uri

SCHEME = "gdelt.services.scheme"


@pytest.mark.parametrize("machine", [False, True])
def test_skos_cli(
    machine: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "runtime data"))
    caplog.set_level(logging.INFO, logger="kn.operator")
    arguments = ["vocabulary", "export", "--format", "skos", "--scheme", SCHEME]
    assert cli.main([*arguments, *(["--json"] if machine else [])]) == 0
    paths = list((tmp_path / "runtime data/skos").glob("*/vocabulary.ttl"))
    assert len(paths) == 1
    graph = Graph().parse(paths[0], format="turtle")
    assert len(list(graph.subjects(SKOS.inScheme, term_uri(SCHEME)))) == 13
    expected = {
        "status": "exported",
        "format": "skos",
        "scheme_id": SCHEME,
        "path": str(paths[0]),
        "concepts": 13,
        "origin": "service_extension",
        "verification_state": "unverified",
        "fallbacks_en": 0,
        "fallbacks_uk": 14,
    }
    if machine:
        assert json.loads(caplog.records[-1].message) == expected
    else:
        assert caplog.records[-1].message == Translator().text("cli.skos_ok", **expected)


def test_skos_cli_unknown_scheme_and_unwritable_output(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    arguments = [
        "--json",
        "vocabulary",
        "export",
        "--format",
        "skos",
        "--data-dir",
        str(tmp_path),
    ]
    assert cli.main([*arguments, "--scheme", "unknown.scheme"]) == 1
    assert json.loads(caplog.records[-1].message) == {"error": {"code": "E_INPUT"}}
    assert not list(tmp_path.iterdir())
    (tmp_path / "skos").write_text("blocked", encoding="ascii")
    assert cli.main([*arguments, "--scheme", SCHEME]) == 1
    assert json.loads(caplog.records[-1].message) == {"error": {"code": "E_INPUT"}}


@pytest.mark.parametrize("domain", ["", "https://example.test", "127.0.0.1", "x..example.test"])
def test_skos_cli_rejects_invalid_namespace_domain(
    domain: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("KN_VOCABULARY_DOMAIN", domain)
    assert (
        cli.main(
            [
                "--json",
                "vocabulary",
                "export",
                "--scheme",
                SCHEME,
                "--format",
                "skos",
                "--data-dir",
                str(tmp_path),
            ]
        )
        == 1
    )
    assert json.loads(caplog.records[-1].message) == {"error": {"code": "E_INPUT"}}
    assert not list(tmp_path.iterdir())
