"""The recorded rules of a retention policy outlive the sweep that read them."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.archive.rules import RULES_NAME, RetentionRules, read_rules
from kn.archive.sweep import RetentionPolicy
from kn.engine.retention import read_policy
from tests.archive.fixtures import AT, LIMITS, batch, capture

SOURCE = batch().source_id
READMIT = {"scope.a": "2026-07-01T00:00:00Z"}


def _policy(root: Path, **fields: object) -> RetentionPolicy | None:
    path = root / "policy.json"
    path.write_text(json.dumps(fields), encoding="ascii")
    return read_policy(path, AT.isoformat())[1]


def test_the_rules_stay_until_a_sweep_gets_another_policy(tmp_path: Path) -> None:
    archive = Archive(tmp_path / "archive")
    archive.commit(batch(), [capture()], limits=LIMITS)
    assert read_rules(archive.root) == RetentionRules()
    policy = _policy(
        tmp_path,
        sources={SOURCE: {"withdraw": True}, "space:kept": {"retention_days": 7}},
        readmit=READMIT,
    )
    archive.enforce_retention(AT, policy)
    rules = read_rules(archive.root)
    assert rules.ended == {SOURCE: "source_retention_ended"}
    assert set(rules.readmitted) == set(READMIT)
    written = (archive.root / RULES_NAME).stat().st_mtime_ns
    for again in (None, policy):
        archive.enforce_retention(AT, again)
        assert read_rules(archive.root) == rules
        assert (archive.root / RULES_NAME).stat().st_mtime_ns == written
    assert archive.verify()["status"] == "verified"
    archive.enforce_retention(AT, RetentionPolicy())
    assert read_rules(archive.root) == RetentionRules()


@pytest.mark.parametrize("rule", [{"withdraw": True}, {"retention_days": 0}])
def test_a_rule_without_any_retention_ends_the_source(rule: dict[str, object]) -> None:
    policy = RetentionPolicy.model_validate({"sources": {SOURCE: rule}})
    assert set(RetentionRules.of(policy).ended) == {SOURCE}


def test_a_scope_is_readmitted_from_its_date_on(tmp_path: Path) -> None:
    policy = _policy(tmp_path, readmit=READMIT)
    assert policy is not None
    rules, since = RetentionRules.of(policy), policy.readmit["scope.a"]
    assert rules.readmits("scope.a", since)
    assert not rules.readmits("scope.a", since - timedelta(microseconds=1))
    assert not rules.readmits("scope.b", since)


@pytest.mark.parametrize(
    "fields",
    [
        {"readmit": {"scope.a": "2026-07-01T00:00:00"}},
        {"readmit": {"scope.a": "2026-07-01"}},
        {"readmit": {"scope/a": "2026-07-01T00:00:00Z"}},
        {"readmits": READMIT},
    ],
    ids=["no-offset", "no-time", "scope", "name"],
)
def test_an_unclear_rule_is_refused(tmp_path: Path, fields: dict[str, object]) -> None:
    with pytest.raises(ArchiveError, match="retention_policy"):
        _policy(tmp_path, **fields)


def test_damaged_rules_are_refused(tmp_path: Path) -> None:
    archive = Archive(tmp_path / "archive")
    archive.commit(batch(), [capture()], limits=LIMITS)
    path = archive.root / RULES_NAME
    path.write_text("{}x", encoding="ascii")
    with pytest.raises(ArchiveError, match="retention_rules"):
        read_rules(archive.root)
    path.unlink()
    path.symlink_to(tmp_path / "elsewhere.json")
    with pytest.raises(ArchiveError, match="archive_symlink"):
        read_rules(archive.root)
