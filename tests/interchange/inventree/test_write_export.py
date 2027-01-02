"""Dry-run plans and approved applies for the InvenTree write export."""

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.evidence.reviews import ReviewItem
from kn.interchange.export.model import ObjectSnapshot, ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.apply import ApplyResult, Writer, apply_plan
from kn.interchange.inventree.export.build import Remote, build_plan
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.gates import (
    approval_reference,
    require_budget,
    require_plan_profile,
    require_reviewed,
)
from kn.interchange.inventree.export.model import NO_PART, OWNER_EDIT
from kn.interchange.inventree.export.prepare import export_profile_for
from kn.interchange.inventree.export.profile import ExportProfile, load_export_profile
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.inventree.losses import loss_report
from kn.interchange.inventree.profiles import load_profiles
from kn.interchange.inventree.snapshots import Comparison
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import Binding, Provenance
from kn.interchange.load import load
from kn.interchange.sync.model import StoredClaim
from kn.interchange.sync.receipts import FieldTarget
from kn.interchange.sync.sent import Sent, SentValues
from kn.interchange.sync.session import Session
from kn.quality.project_root import discover_project_root
from tests.books.export_rights import BookCase, Exported, check_export
from tests.interchange.builders import ORG, evident, identity, provenance
from tests.interchange.ledger_fixture import claim, kn
from tests.organization_roles import MANUFACTURER, ROLE

ROOT = discover_project_root()
AT = datetime(2026, 6, 15, tzinfo=UTC)
ORIGIN = "https://inventree.localhost/api"
INSTANCE = "fixture"
SOURCE = f"microelectronics:{INSTANCE}"
NAME = "organization.name"
_AS_OF = "2026-06-15T00:00:00Z"


class Memory(Writer):
    """A counterpart that keeps the JSON text `perform` sends, unless a read is planted."""

    def __init__(self, reads: dict[str, str] | None = None) -> None:
        self.reads = reads or {}
        self.created: list[tuple[str, dict[str, object]]] = []
        self.writes: list[tuple[str, str, str, str]] = []
        self.bound: list[tuple[str, str, str]] = []
        self._values: dict[tuple[str, str, str], str] = {}
        self._next = 1

    def create(self, resource: str, body: dict[str, object]) -> str:
        key = str(self._next)
        self._next += 1
        self.created.append((resource, body))
        return key

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writes.append((resource, key, field_id, value))
        self._values[(resource, key, field_id)] = value

    def read(self, resource: str, key: str, field_id: str, intended: str) -> str:
        planted = self.reads.get(field_id)
        if planted is not None:
            return planted
        return self._values[(resource, key, field_id)]

    def current(self, resource: str, key: str, field_id: str, shown: str) -> str:
        return self._values.get((resource, key, field_id), "null")

    def moved(self, binding: Binding) -> bool:
        return False

    def exists(self, resource: str, key: str) -> bool:
        return True

    def find(self, resource: str, body: dict[str, object], kn_id: str) -> tuple[str, ...]:
        return ()

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        self.bound.append((model, key, kn_id))


def test_supply_profile_leaves_part_creation_off() -> None:
    profile = load_export_profile(ROOT, "supply")
    assert profile == ExportProfile(
        profile_id="supply", create_parts=False, create_categories=False
    )


def test_vl_itree_profile_creates_parts_and_not_categories() -> None:
    profile = load_export_profile(ROOT, "vl-itree")
    assert profile == ExportProfile(
        profile_id="vl-itree", create_parts=True, create_categories=False
    )


def test_a_plan_uses_the_instance_export_profile() -> None:
    assert export_profile_for(ROOT, "vl-itree", None) == "vl-itree"
    with pytest.raises(ExportError, match="export profile named by the instance"):
        export_profile_for(ROOT, "vl-itree", "supply")


def test_a_plan_is_deterministic_and_omits_a_restricted_value(tmp_path: Path) -> None:
    plan = _company_plan("KN Export")
    again = _company_plan("KN Export")
    assert plan.plan_id == again.plan_id
    assert plan.document() == again.document()
    assert plan.estimate["total"] > 0
    assert plan.losses
    saved = save_plan(tmp_path, plan)
    assert load_plan(tmp_path, plan.plan_id).plan_id == plan.plan_id
    assert saved.name == "plan.json"
    assert "delete" not in json.dumps(plan.document())


def test_a_manufacturer_part_without_a_part_is_not_exportable() -> None:
    plan = _part_plan(create_parts=False)
    assert plan.objects == ()
    assert plan.blocked[0].reason == NO_PART
    assert "secret description" not in json.dumps(plan.document())


def test_part_creation_is_ordered_before_the_manufacturer_part() -> None:
    plan = _part_plan(create_parts=True)
    resources = [item.resource for item in plan.objects]
    assert resources.index("part") < resources.index("manufacturer_part")
    assert any(
        field.after == "secret description" for item in plan.objects for field in item.fields
    )


def test_apply_reads_back_and_a_second_apply_sends_nothing(tmp_path: Path) -> None:
    plan = _company_plan("KN Export")
    writer = Memory()
    first = _apply(tmp_path, plan, writer)
    assert first.receipts[0].outcome == "read_back_equal"
    sent = (list(writer.created), list(writer.writes))
    second = _apply(tmp_path, plan, writer)
    assert (writer.created, writer.writes) == (sent[0], sent[1])
    assert second.receipts == ()
    assert second.skipped == 1


def test_a_value_set_back_after_a_change_is_written_again(tmp_path: Path) -> None:
    writer = Memory()
    _apply(tmp_path, _company_plan("First"), writer)
    binding = _session(tmp_path).rows().bindings[0]
    for before, after in (("First", "Second"), ("Second", "First")):
        plan = _plan(
            Snapshot(
                _AS_OF,
                (
                    company_object(
                        kn("b1"), Reading(NAME, "added", after, True, rights="permitted")
                    ),
                ),
            ),
            bindings=(binding,),
            remotes=(Remote("company", binding.counterpart_key, {NAME: before}),),
            last_writes={("company", binding.counterpart_key, NAME): before},
        )
        result = _apply(tmp_path, plan, writer)
        assert [item.written.value for item in result.receipts if item.written] == [
            value_text(after)
        ]
    assert [item[3] for item in writer.writes] == [
        value_text(name) for name in ("First", "Second", "First")
    ]


def test_a_rounded_price_reads_back_equal(tmp_path: Path) -> None:
    plan = _price_plan("0.0012345678")
    price = next(
        field
        for item in plan.objects
        for field in item.fields
        if field.field_id == "price.unit_price"
    )
    assert price.scale == 6
    writer = Memory({"price.unit_price": value_text("0.001235")})
    result = _apply(tmp_path, plan, writer)
    assert result.receipts[0].outcome == "read_back_equal"


def test_an_owner_edit_is_claimed_and_not_written(tmp_path: Path) -> None:
    plan = _edited_company()
    assert plan.objects == ()
    assert plan.conflicts[0].reason == OWNER_EDIT
    writer = Memory()
    reviews: list[ReviewItem] = []
    result = _apply(tmp_path, plan, writer, reviews.extend)
    assert writer.writes == []
    assert writer.created == []
    assert result.claims == 1
    assert reviews[0].kind == "owner_override"
    session = _session(tmp_path)
    assert any(
        isinstance(body, StoredClaim) for kind, body in session.journal.read() if kind == "claim"
    )


def test_an_unapproved_instance_and_a_drifted_schema_refuse_apply() -> None:
    try:
        approval_reference({"exchange": {"direction": "import", "field_ownership": []}})
    except ExportError as error:
        assert error.reason == "configuration"
    else:
        raise AssertionError("an instance without write approval applied")
    try:
        require_plan_profile(
            {"exchange": {"export_profile": "vl-itree", "write_approval_reference": "x"}},
            "supply",
        )
    except ExportError as error:
        assert error.reason == "configuration"
    else:
        raise AssertionError("a plan of another export profile applied")
    adapter = load_profiles(ROOT)[0]
    comparison = Comparison(adapter, None)
    try:
        require_reviewed(comparison, "0" * 64)
    except ExportError as error:
        assert error.reason == "schema_drift"
    else:
        raise AssertionError("a different schema digest applied")
    try:
        require_budget(10, 1)
    except ExportError as error:
        assert error.reason == "budget_exhausted"
    else:
        raise AssertionError("a plan over the budget applied")


def test_plan_and_apply_are_commands(capsys: pytest.CaptureFixture[str]) -> None:
    from kn.cli import main

    with pytest.raises(SystemExit) as caught:
        main(["inventree", "plan", "--help"])
    assert caught.value.code == 0
    assert "--profile" in capsys.readouterr().out
    with pytest.raises(SystemExit) as applying:
        main(["inventree", "apply", "--help"])
    assert applying.value.code == 0
    assert "--plan" in capsys.readouterr().out


def test_the_plan_passes_the_book_rights_fixture(book_rights_cases: tuple[BookCase, ...]) -> None:
    check_export(_book_export, book_rights_cases)


def _book_export(audience: Audience, cases: tuple[BookCase, ...] | list[BookCase]) -> Exported:
    plan = build_plan(
        instance=INSTANCE,
        export_profile=ExportProfile(
            profile_id="books", create_parts=True, create_categories=False
        ),
        adapter=_adapter(),
        schema_digest=_adapter().schema_digest,
        contract=load(ROOT),
        snapshot=_books(cases),
        audience=audience,
        owners=_adapter().field_owners(INSTANCE, "owner_private"),
        remotes=(Remote("company", "1", {ROLE: MANUFACTURER}),),
        bindings=(_binding("company", "core.organization", ORG, "1"),),
        last_writes={},
    )
    text = json.dumps(plan.document())
    written = {case.source_id: int(case.source_id in text) for case in cases}
    excluded = {case.source_id: int(case.source_id not in text) for case in cases}
    return Exported(written, excluded)


def _books(cases: tuple[BookCase, ...] | list[BookCase]) -> Snapshot:
    objects = []
    for index, case in enumerate(cases, start=1):
        objects.append(
            ObjectSnapshot(
                kn_id=kn(f"c{index}"),
                class_id="core.manufacturer_part",
                state="active",
                attributes=tuple(
                    evident(item, "permitted")
                    for item in (
                        {
                            "field_id": "part.manufacturer",
                            "normalizer": "identifier-v1",
                            "original": ORG,
                            "normalized": ORG,
                        },
                        {
                            "field_id": "part.mpn",
                            "normalizer": "mpn-v1",
                            "original": f"BOOK-{index}",
                            "normalized": f"BOOK-{index}",
                        },
                    )
                ),
                readings=(
                    Reading(
                        field_id="part.description_short",
                        change="added",
                        value=case.source_id,
                        has_value=True,
                        provenance=provenance(),
                        rights=str(case.evidence[0]["rights"]),
                        source_id=case.source_id,
                    ),
                ),
            )
        )
    return Snapshot(_AS_OF, tuple(objects))


def company_object(kn_id: str, *readings: Reading) -> ObjectSnapshot:
    """An organization. Its identity attribute is the name that its readings state."""
    name = next((str(item.value) for item in readings if item.field_id == NAME), "Seller")
    named = identity(load(ROOT), "core.organization", "permitted", name=name)
    return ObjectSnapshot(kn_id, "core.organization", "active", attributes=named, readings=readings)


def _company_plan(name: str):
    reading = Reading(
        NAME, "added", name, True, rights="permitted", source_id="microelectronics:fixture"
    )
    snapshot = Snapshot(_AS_OF, (company_object(kn("b1"), reading),))
    return _plan(snapshot)


def _part_plan(*, create_parts: bool):
    reading = Reading(
        "part.description_short", "added", "secret description", True, rights="permitted"
    )
    base = _offer_snapshot()
    company, part, _offer = base.objects
    snapshot = Snapshot(_AS_OF, (replace(part, readings=(reading,)),))
    return _plan(
        snapshot,
        ExportProfile(profile_id="supply", create_parts=create_parts),
        bindings=(_binding("company", company.class_id, company.kn_id, "1"),),
        remotes=(Remote("company", "1", {ROLE: MANUFACTURER}),),
    )


def _price_plan(price: str):
    conditions = {"price.currency": "USD", "price.customer_class": "account", "price.quantity": "1"}
    readings = (
        Reading("price.quantity", "added", "1", True, conditions=conditions, rights="permitted"),
        Reading(
            "price.unit_price", "added", price, True, conditions=conditions, rights="permitted"
        ),
        Reading("price.currency", "added", "USD", True, conditions=conditions, rights="permitted"),
    )
    return _plan(_offer_snapshot(readings), ExportProfile(profile_id="supply", create_parts=True))


def _offer_snapshot(*breaks: tuple[Reading, ...]) -> Snapshot:
    """One offer with its company and part, and a price observation for each tuple of readings."""
    offer = ObjectSnapshot(
        kn("b3"),
        "core.supplier_offer",
        "active",
        attributes=tuple(
            evident(item, "permitted")
            for item in (
                {
                    "field_id": "offer.sku",
                    "normalizer": "identifier-v1",
                    "original": "SKU-1",
                    "normalized": "SKU-1",
                },
                {
                    "field_id": "offer.supplier",
                    "normalizer": "identifier-v1",
                    "original": kn("b1"),
                    "normalized": kn("b1"),
                },
                {
                    "field_id": "offer.variant",
                    "normalizer": "identifier-v1",
                    "original": kn("b2"),
                    "normalized": kn("b2"),
                },
            )
        ),
    )
    observations = tuple(
        ObservationSnapshot("core.price_observation", kn("b3"), "core.supplier_offer", readings)
        for readings in breaks
    )
    company = company_object(kn("b1"), Reading(NAME, "added", "Seller", True, rights="permitted"))
    part = ObjectSnapshot(
        kn("b2"),
        "core.manufacturer_part",
        "active",
        attributes=tuple(
            evident(item, "permitted")
            for item in (
                {
                    "field_id": "part.mpn",
                    "normalizer": "mpn-v1",
                    "original": "MPN-1",
                    "normalized": "MPN-1",
                },
                {
                    "field_id": "part.manufacturer",
                    "normalizer": "identifier-v1",
                    "original": kn("b1"),
                    "normalized": kn("b1"),
                },
            )
        ),
        readings=(Reading("part.mpn", "added", "MPN-1", True, rights="permitted"),),
    )
    return Snapshot(_AS_OF, (company, part, offer), observations)


def _edited_company():
    reading = Reading(NAME, "added", "KN Export", True, rights="permitted")
    snapshot = Snapshot(_AS_OF, (company_object(kn("b1"), reading),))
    binding = _binding("company", "core.organization", kn("b1"), "9")
    remote = Remote("company", "9", {NAME: "Owner Edit"})
    return _plan(
        snapshot,
        bindings=(binding,),
        remotes=(remote,),
        last_writes={("company", "9", NAME): "KN Export"},
    )


def _sent(writes: dict[FieldTarget, object]) -> SentValues:
    """Each plain value stands for a write that was read back."""
    return {
        target: value if isinstance(value, tuple) else (Sent(value, AT, True),)
        for target, value in writes.items()
    }


def _plan(snapshot: Snapshot, profile: ExportProfile | None = None, **extra: object):
    adapter = _adapter()
    contract = load(ROOT)
    assert loss_report(adapter, contract)
    return build_plan(
        instance=INSTANCE,
        export_profile=profile or ExportProfile(profile_id="supply"),
        adapter=adapter,
        schema_digest=adapter.schema_digest,
        contract=contract,
        snapshot=snapshot,
        audience=extra.get("audience", Audience(name="internal")),
        owners=extra.get("owners", adapter.field_owners(INSTANCE, "owner_private")),
        remotes=extra.get("remotes", ()),
        bindings=extra.get("bindings", ()),
        last_writes=_sent(extra.get("last_writes", {})),
        history=extra.get("history"),
        waiting=extra.get("waiting", frozenset()),
        source=SOURCE,
        stated_roles=extra.get("stated_roles"),
        started=extra.get("started", frozenset()),
    )


def _apply(
    data_dir: Path,
    plan,
    writer: Memory,
    record: Callable[[tuple[ReviewItem, ...]], None] | None = None,
    require_current: Callable[[], None] = lambda: None,
) -> ApplyResult:
    return apply_plan(
        plan,
        session=_session(data_dir),
        writer=writer,
        adapter=_adapter(),
        owners=_adapter().field_owners(INSTANCE, "owner_private"),
        at=AT,
        origin=ORIGIN,
        record_reviews=record or (lambda items: None),
        require_current=require_current,
    )


def _session(data_dir: Path) -> Session:
    return Session(data_dir, INSTANCE, load(ROOT), claim("export"))


def _adapter():
    return next(item for item in load_profiles(ROOT) if item.profile_id == "api-570")


def _listed(*bindings: Binding) -> tuple[Remote, ...]:
    """InvenTree still has each bound object, without a value to compare."""
    return tuple(Remote(item.resource, item.counterpart_key, {}) for item in bindings)


def _binding(resource: str, class_id: str, kn_id: str, key: str) -> Binding:
    return Binding(
        INSTANCE,
        resource,
        class_id,
        key,
        kn_id,
        "1",
        AT,
        "active",
        "none",
        None,
        None,
        "owner_private",
        Provenance(claim("bound").claim_key, ORIGIN, AT, "owner_private", "1"),
        "",
    )
