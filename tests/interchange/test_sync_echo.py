"""An echo that only re-represents KN's last write never becomes a counterpart claim."""

import json
from pathlib import Path

import pytest

from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync.compare import decide, snapshot
from kn.interchange.sync.model import ACTION_NONE, FieldView, Observation, Write
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import (
    BOUND,
    CLASS_ID,
    COUNTERPART,
    RECORDED,
    RESOURCE,
    claim,
    kn,
)

ROOT = Path(__file__).resolve().parents[2]
HEIGHT = "physical.height"
MPN = "part.mpn"


def _view(
    last: object,
    counterpart: object,
    *,
    kind: str,
    unit: str | None = None,
    scale: int | None = None,
    field_id: str = HEIGHT,
) -> FieldView:
    return FieldView(
        field_id,
        "kn",
        last,
        last,
        counterpart,
        last,
        "third_party",
        "first_party",
        value_kind=kind,
        unit=unit,
        scale=scale,
    )


@pytest.mark.parametrize(
    ("last", "counterpart", "unit", "scale"),
    [
        ("1.50", "1.5", "m", None),
        ("1.5", 1.5, "m", None),
        ("2", 2, "m", None),
        ("0.123456", "0.1235", "m", 4),
        ("1.25", "1.2", "m", 1),
        ("1.25", "1.3", "m", 1),
        ("1.25", "1.20000", "m", 1),
        ("0.01", {"unit": "mm", "value": "10"}, "m", None),
        ("0.0254", {"unit": "in", "value": 1}, "m", None),
        ("0.0254", {"unit": "in", "value": "1.0"}, "m", 3),
    ],
)
def test_a_number_that_differs_only_in_form_rounding_or_unit_is_an_echo(
    last: object, counterpart: object, unit: str | None, scale: int | None
) -> None:
    decision = decide(_view(last, counterpart, kind="decimal", unit=unit, scale=scale))
    assert decision.echo is True
    assert decision.claim is None
    assert decision.action == ACTION_NONE


@pytest.mark.parametrize(
    ("last", "counterpart", "unit", "scale"),
    [
        ("0.123456", "0.1235", "m", None),
        ("0.123456", "0.1236", "m", 4),
        ("1.25", "1.4", "m", 1),
        ("1.25", "1.3", "m", -1),
        ("0.01", {"unit": "mm", "value": "11"}, "m", None),
        ("0.01", {"unit": "furlong", "value": "1"}, "m", None),
        ("0.01", {"unit": "s", "value": "0.01"}, "m", None),
        ("0.01", {"unit": "mm", "value": "10", "note": "x"}, "m", None),
        ("1", True, "m", None),
        ("1", "NaN", "m", None),
        ("1", "1e999999", "m", None),
    ],
)
def test_a_number_that_really_changed_is_a_claim(
    last: object, counterpart: object, unit: str | None, scale: int | None
) -> None:
    decision = decide(_view(last, counterpart, kind="decimal", unit=unit, scale=scale))
    assert decision.echo is False
    assert decision.claim is not None


def test_text_that_differs_only_in_whitespace_is_an_echo() -> None:
    for counterpart in ("  LM358   DR ", "LM358\u00a0DR\n", "LM358\tDR"):
        decision = decide(_view("LM358 DR", counterpart, kind="text", field_id=MPN))
        assert decision.echo is True, counterpart
    for counterpart in ("LM358DR", "lm358 dr"):
        decision = decide(_view("LM358 DR", counterpart, kind="text", field_id=MPN))
        assert decision.echo is False, counterpart
        assert decision.claim is not None


def test_a_field_without_a_kind_keeps_exact_equality() -> None:
    view = FieldView(HEIGHT, "kn", "1.5", "1.5", "1.50", "1.5", "third_party", "first_party")
    assert decide(view).echo is False


def test_a_session_uses_the_catalog_kind_unit_and_the_counterpart_scale(tmp_path: Path) -> None:
    session = Session(tmp_path, COUNTERPART, load(ROOT), claim("sync"))
    binding = Binding(
        COUNTERPART,
        RESOURCE,
        CLASS_ID,
        "part:1001",
        kn("a1"),
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim("a1"),
    )
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, RESOURCE, CLASS_ID, HEIGHT, "kn", "permitted"))
    for counterpart, scale in (("0.0013", 4), ({"unit": "mm", "value": "1.25"}, None)):
        decision = session.observe(
            Observation(
                binding,
                HEIGHT,
                "0.00125",
                "0.00125",
                counterpart,
                "0.00125",
                "third_party",
                "first_party",
                RECORDED,
                counterpart_scale=scale,
            )
        )
        assert decision.echo is True
    assert session.claims() == ()


class Padded:
    """A counterpart that stores what it is sent in its own decimal form."""

    def __init__(self, stored: str) -> None:
        self.stored = stored
        self.writes = 0

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writes += 1

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.stored


@pytest.mark.parametrize(
    ("stored", "outcome", "state"),
    [
        ('"0.100000"', "read_back_equal", "in_sync"),
        ('{"unit": "mm", "value": "100"}', "read_back_equal", "in_sync"),
        ('"0.1001"', "read_back_differs", "both_changed"),
    ],
)
def test_a_read_back_in_the_counterpart_form_is_equal(
    tmp_path: Path, stored: str, outcome: str, state: str
) -> None:
    session = Session(tmp_path, COUNTERPART, load(ROOT), claim("sync"))
    binding = Binding(
        COUNTERPART,
        RESOURCE,
        CLASS_ID,
        "part:1001",
        kn("a1"),
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim("a1"),
    )
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, RESOURCE, CLASS_ID, HEIGHT, "kn", "permitted"))
    base, after = snapshot("1", "0.2"), snapshot("2", "0.1")
    write = Write(binding, HEIGHT, "kn", base, after, RECORDED, "permitted")
    receipt = session.perform(Padded(stored), write)
    assert receipt.outcome == outcome
    assert receipt.sync_state == state
    assert json.loads(receipt.read_back.value) == json.loads(stored)
