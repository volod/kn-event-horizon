"""Golden English and stable JSON at the normal review CLI entry point."""

import json
import logging
from pathlib import Path

import pytest

from kn import cli
from kn.keys.forms import KeyFormError
from kn.review import operator
from kn.review.authorization import AuthorizationError
from kn.review.reversal import OpposedDecision
from tests.review.test_queue import decision
from tests.sample_keys import KN_ID, sample_key

FIXTURES = Path(__file__).parent / "fixtures" / "cli.json"


@pytest.mark.parametrize("case", json.loads(FIXTURES.read_text()), ids=lambda case: case["id"])
def test_review_cli_golden(case, monkeypatch, caplog):
    def operation(*args, **options):
        if case.get("error"):
            raise AuthorizationError("fixture")
        return case["result"]

    monkeypatch.setattr(operator, "operation", operation)
    with caplog.at_level(logging.INFO):
        code = cli.main(case["arguments"])
    assert code == case["code"]
    assert caplog.records[-1].message == case["output"]


def test_review_parser_requires_scope_and_refuses_reviewer_injection():
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["review", "decide", "--reviewer", "human:fake"])


def test_only_an_identity_item_accepts_a_kn_id_as_its_choice():
    operator._check_forms(sample_key("idreview"), KN_ID)
    with pytest.raises(KeyFormError):
        operator._check_forms(sample_key("reviewitem"), KN_ID)


def test_a_reversal_is_explained_with_the_earlier_decision(monkeypatch, caplog):
    earlier = decision("reject")
    given = {}

    def operation(*args, **options):
        given.update(options["details"])
        raise OpposedDecision(earlier)

    monkeypatch.setattr(operator, "operation", operation)
    command = ["review", "decide", "--item", sample_key("reviewitem"), "--outcome", "accept"]
    command += ["--request-id", "r", "--performed-at", "2026-03-01T12:00:00Z", "--reason", "x"]
    command += ["--evidence", "review:fixture", "--override", earlier.decision_id]
    with caplog.at_level(logging.INFO):
        assert cli.main(command) == 1
        assert cli.main([*command, "--json"]) == 1
    shown, wire = (record.message for record in caplog.records[-2:])
    assert given["override"] == earlier.decision_id
    assert earlier.reason in shown and f"--override {earlier.decision_id}" in shown
    error = json.loads(wire)["error"]
    assert (error["code"], error["decision_id"]) == ("E_REVIEW_OPPOSED", earlier.decision_id)
