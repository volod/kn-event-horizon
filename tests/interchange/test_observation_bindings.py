"""Each observation of one subject, and a template with no KN ID, has its own binding."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from kn.interchange.export.observations import SERIES_CONDITION, wire_conditions
from kn.interchange.ledger import project
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.ledger.series import observation_series
from kn.interchange.load import load
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Write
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
PRICE = "core.price_observation"
PARAMETER = "core.parameter_observation"
BREAKS = "supplier_price_break"
PARAMETERS = "parameter"
TEMPLATES = "parameter_template"
PRICE_FIELD = "price.unit_price"
OFFER = kn("a1")
PART = kn("b1")
FIELD = "param.operating_temp_min_max"
OTHER_FIELD = "param.process_node"
WRITTEN = "0.0012345678"
ROUNDED = "0.001235"
BEYOND = "0.001234"


def _series(quantity: str) -> str:
    return observation_series(
        {
            "price.currency": "USD",
            "price.customer_class": "account",
            "price.quantity": quantity,
        }
    )


def _parameter(field_id: str) -> str:
    return observation_series({"parameter": field_id})


def _binding(
    resource: str,
    class_id: str,
    key: str,
    subject: str | None,
    series: str,
    *,
    name: str = "a1",
) -> Binding:
    return Binding(
        counterpart_id=COUNTERPART,
        resource=resource,
        class_id=class_id,
        counterpart_key=key,
        kn_id=subject,
        binding_version="1",
        bound_at=BOUND,
        status="active",
        redirect_state="none",
        redirect_kn_id=None,
        ended_at=None,
        rights="permitted",
        provenance=claim(name),
        series=series,
    )


def _session(tmp: Path) -> Session:
    return Session(tmp, COUNTERPART, load(ROOT), claim("sync"))


def _price(key: str, quantity: str) -> Binding:
    return _binding(BREAKS, PRICE, key, OFFER, _series(quantity))


def _reading(key: str, field_id: str) -> Binding:
    return _binding(PARAMETERS, PARAMETER, key, PART, _parameter(field_id), name="b1")


def _template(key: str, field_id: str) -> Binding:
    return _binding(TEMPLATES, PARAMETER, key, None, field_id, name="template")


class Store:
    """A counterpart that returns one fixed JSON value."""

    def __init__(self, stored: str, *, crash: bool = False) -> None:
        self.stored = stored
        self.crash = crash
        self.writes = 0
        self.reads = 0

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.last = (resource, key, field_id, value)
        self.writes += 1
        if self.crash:
            raise RuntimeError("crash")

    def read(self, resource: str, key: str, field_id: str) -> str:
        self.last = (resource, key, field_id)
        self.reads += 1
        return self.stored


def test_a_price_series_matches_the_wire_series() -> None:
    conditions = {
        "price.currency": "USD",
        "price.customer_class": "account",
        "price.quantity": "1",
    }
    assert wire_conditions(conditions) == {SERIES_CONDITION: observation_series(conditions)}


def test_two_breaks_and_two_parameters_bind_and_replay(tmp_path: Path) -> None:
    session = _session(tmp_path)
    bindings = (
        _price("91", "1"),
        _price("92", "100"),
        _reading("41", FIELD),
        _reading("42", OTHER_FIELD),
        _template("7", FIELD),
        _template("8", OTHER_FIELD),
    )
    for binding in bindings:
        session.bind(binding)
    with pytest.raises(LedgerError) as same_break:
        session.bind(_price("93", "1"))
    assert same_break.value.rule == "duplicate_binding"
    with pytest.raises(LedgerError) as same_field:
        session.bind(_template("9", FIELD))
    assert same_field.value.rule == "duplicate_binding"
    with pytest.raises(LedgerError) as empty:
        session.bind(replace(_template("9", "param.other"), kn_id=""))
    assert empty.value.location == ("kn_id",)
    assert session.rows().bindings == bindings
    first = project(session.rows(), load(ROOT))
    assert project(_session(tmp_path).rows(), load(ROOT)) == first
    assert len(first["bindings"]) == len(bindings)
    assert {row["series"] for row in first["bindings"]} == {
        _series("1"),
        _series("100"),
        _parameter(FIELD),
        _parameter(OTHER_FIELD),
        FIELD,
        OTHER_FIELD,
    }
    assert {row["kn_id"] for row in first["bindings"] if row["resource"] == TEMPLATES} == {None}


def test_a_binding_ends_once_and_its_series_binds_again(tmp_path: Path) -> None:
    session = _session(tmp_path)
    first = _price("91", "1")
    session.bind(first)
    # A clock that runs behind does not end a binding before it began.
    session.end(first, BOUND - timedelta(days=1))
    (ended,) = session.rows().bindings
    assert (ended.status, ended.ended_at) == ("counterpart_missing", first.bound_at)
    before = session.journal.read()
    for refused in (first, ended):
        with pytest.raises(LedgerError) as twice:
            session.end(refused, RECORDED)
        assert twice.value.rule == "reference"
    assert session.journal.read() == before
    session.bind(_price("92", "1"))
    projected = project(session.rows(), load(ROOT))["bindings"]
    assert sorted((row["counterpart_key"], row["status"]) for row in projected) == [
        ("91", "counterpart_missing"),
        ("92", "active"),
    ]


def test_an_object_still_binds_once_and_needs_an_empty_series(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding(RESOURCE, CLASS_ID, "11", OFFER, "")
    session.bind(binding)
    with pytest.raises(LedgerError) as second:
        session.bind(_binding(RESOURCE, CLASS_ID, "12", OFFER, ""))
    assert second.value.rule == "duplicate_binding"
    before = session.journal.read()
    with pytest.raises(LedgerError) as marked:
        session.bind(replace(binding, counterpart_key="13", series=_series("1")))
    assert marked.value.hint == "leave the series empty for an object"
    with pytest.raises(LedgerError) as bare:
        session.bind(replace(_price("94", "1"), series=""))
    assert bare.value.hint == "name the series of this observation"
    assert session.journal.read() == before


def test_a_carried_parameter_uses_its_field_as_the_series(tmp_path: Path) -> None:
    session = _session(tmp_path)
    first = _binding(PARAMETERS, PARAMETER, "51", PART, "offer.authorized")
    second = _binding(PARAMETERS, PARAMETER, "52", PART, "offer.minimum_order_quantity")
    session.bind(first)
    session.bind(second)
    with pytest.raises(LedgerError) as same:
        session.bind(_binding(PARAMETERS, PARAMETER, "53", PART, "offer.authorized"))
    assert same.value.rule == "duplicate_binding"
    assert session.rows().bindings == (first, second)


@pytest.mark.parametrize(("kind", "name"), [("binding", "series"), ("intent", "scale")])
def test_a_line_without_one_of_its_facts_refuses_the_journal(
    tmp_path: Path, kind: str, name: str
) -> None:
    session = _session(tmp_path)
    binding = _price("91", "1")
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, BREAKS, PRICE, PRICE_FIELD, "kn", "permitted"))
    values = snapshot("1", "0"), snapshot("2", WRITTEN)
    write = Write(binding, PRICE_FIELD, "kn", *values, RECORDED, "permitted", scale=6)
    session.perform(Store(f'"{ROUNDED}"'), write)
    assert session.rows().bindings
    path = session.journal.path
    lines = [json.loads(text) for text in path.read_text(encoding="ascii").splitlines()]
    for line in lines:
        if line["kind"] == kind:
            del line["body"][name]
    text = "".join(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n" for line in lines)
    path.write_text(text, encoding="ascii")
    with pytest.raises(ValueError, match="invalid exchange ledger"):
        session.journal.read()


def test_a_template_does_not_redirect(tmp_path: Path) -> None:
    session = _session(tmp_path)
    template = replace(_template("7", FIELD), status="redirected", redirect_state="redirect")
    with pytest.raises(LedgerError) as error:
        session.bind(replace(template, redirect_kn_id=OFFER))
    assert error.value.hint == "keep a template from redirecting"
    assert session.journal.read() == ()


@pytest.mark.parametrize(
    ("stored", "scale", "outcome", "recover"),
    [
        (f'"{ROUNDED}"', 6, "read_back_equal", False),
        (f'"{ROUNDED}"', 6, "read_back_equal", True),
        (f'"{BEYOND}"', 6, "read_back_differs", False),
        (f'"{BEYOND}"', 6, "read_back_differs", True),
        (f'"{ROUNDED}"', None, "read_back_differs", False),
    ],
)
def test_a_rounded_price_reads_back_at_the_declared_scale(
    tmp_path: Path, stored: str, scale: int | None, outcome: str, recover: bool
) -> None:
    session = _session(tmp_path)
    binding = _price("91", "1")
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, BREAKS, PRICE, PRICE_FIELD, "kn", "permitted"))
    write = Write(
        binding,
        PRICE_FIELD,
        "kn",
        snapshot("1", "0"),
        snapshot("2", WRITTEN),
        RECORDED,
        "permitted",
        scale=scale,
    )
    store = Store(stored, crash=recover)
    if recover:
        with pytest.raises(RuntimeError, match="crash"):
            session.perform(store, write)
        receipt = session.perform(store, write)
        assert store.writes == 1
    else:
        receipt = session.perform(store, write)
    assert receipt.outcome == outcome
    assert json.loads(receipt.read_back.value) == json.loads(stored)
    if outcome == "read_back_equal":
        assert receipt.sync_state == "in_sync"


def test_a_negative_scale_is_refused_before_the_intent(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _price("91", "1")
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, BREAKS, PRICE, PRICE_FIELD, "kn", "permitted"))
    write = Write(
        binding,
        PRICE_FIELD,
        "kn",
        snapshot("1", "0"),
        snapshot("2", WRITTEN),
        RECORDED,
        "permitted",
        scale=-1,
    )
    before = session.journal.read()
    with pytest.raises(LedgerError) as error:
        session.perform(Store(f'"{ROUNDED}"'), write)
    assert error.value.hint == "declare a scale of zero or more"
    assert session.journal.read() == before


def test_a_boolean_scale_refuses_the_journal(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _price("91", "1")
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, BREAKS, PRICE, PRICE_FIELD, "kn", "permitted"))
    write = Write(
        binding,
        PRICE_FIELD,
        "kn",
        snapshot("1", "0"),
        snapshot("2", WRITTEN),
        RECORDED,
        "permitted",
        scale=6,
    )
    session.perform(Store(f'"{ROUNDED}"'), write)
    path = session.journal.path
    lines = path.read_text(encoding="ascii").splitlines()
    replaced = []
    for text in lines:
        line = json.loads(text)
        if line["kind"] == "intent":
            line["body"]["scale"] = True
        replaced.append(json.dumps(line, sort_keys=True, separators=(",", ":")))
    path.write_text("\n".join(replaced) + "\n", encoding="ascii")
    with pytest.raises(ValueError, match="invalid exchange ledger"):
        session.rows()
