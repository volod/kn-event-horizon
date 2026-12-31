"""An import and a rebuild accept the ledger of a field that was written or edited again."""

from collections.abc import Callable

import pytest

from kn.interchange.inventree.export.review import Verdict
from kn.interchange.inventree.imports.ledger import record
from kn.interchange.ledger import project
from kn.interchange.ledger.model import FieldSync
from kn.interchange.load import load
from tests.interchange.inventree.test_stale_edits import (
    BREAKS,
    PRICE,
    Owner,
    _company,
    _kn,
    _prices,
    owner,
)
from tests.interchange.inventree.test_write_export import INSTANCE, NAME, ROOT, _adapter, _session

__all__ = ["owner"]
EDIT = "Owner Edit"


def _write(owner: Owner, name: str) -> None:
    assert len(owner.apply(owner.plan(_kn(_company(name=name)))).receipts) == 1


def _twice(owner: Owner) -> None:
    _write(owner, "A")
    _write(owner, "B")


def _edited(owner: Owner) -> None:
    """KN writes a name, the owner changes it, and the next apply records the edit."""
    _write(owner, "A")
    owner.row()["name"] = EDIT
    assert owner.apply(owner.plan(_kn(_company(name="A")))).claims == 1


def _rejected(owner: Owner) -> None:
    """A reviewer keeps the value of KN, and the next apply writes it again."""
    _edited(owner)
    (candidate,) = owner.opened[0].candidates
    owner.verdicts[candidate] = Verdict("decision", accepted=False)
    _write(owner, "A")


def _edited_again(owner: Owner) -> None:
    """The owner enters the same value once more after KN replaced it."""
    _rejected(owner)
    owner.row()["name"] = EDIT
    assert owner.apply(owner.plan(_kn(_company(name="A")))).claims == 1


def _returned(owner: Owner) -> None:
    """The third write compares the same values as the first one that replaced a name."""
    for name in ("A", "B", "A", "B"):
        _write(owner, name)


def _replaced_break(owner: Owner) -> None:
    owner.apply(owner.plan(_prices("0.42")))
    owner.apply(owner.plan(_prices("0.55")))
    (key,) = owner.site.objects[BREAKS]
    owner.site.delete(BREAKS, key)
    owner.apply(owner.plan(_prices("0.42")))
    owner.apply(owner.plan(_prices("0.55")))


HISTORIES = {
    "twice": (_twice, NAME, "in_sync", '"B"'),
    "edited": (_edited, NAME, "counterpart_changed", f'"{EDIT}"'),
    "rejected": (_rejected, NAME, "in_sync", '"A"'),
    "edited-again": (_edited_again, NAME, "counterpart_changed", f'"{EDIT}"'),
    "returned": (_returned, NAME, "in_sync", '"B"'),
    "replaced-break": (_replaced_break, PRICE, "in_sync", '"0.55"'),
}


def _sync(owner: Owner, field_id: str) -> FieldSync:
    """The current row of a field, which is the last one when its object was replaced."""
    return [row for row in _session(owner.data).rows().sync if row.field_id == field_id][-1]


@pytest.mark.parametrize("name", sorted(HISTORIES))
def test_an_import_and_a_replay_accept_what_applies_wrote(owner: Owner, name: str) -> None:
    history: Callable[[Owner], None]
    history, field_id, state, value = HISTORIES[name]
    history(owner)
    contract, journal = load(ROOT), _session(owner.data).journal
    owners = _adapter().field_owners(INSTANCE, "owner_private")
    sizes = []
    for _ in range(2):
        record(owner.data, INSTANCE, contract, owners, (), (), {}, (), frozenset(), owner.at)
        sizes.append(len(journal.read()))
    assert sizes[0] == sizes[1], "a repeated import adds nothing"
    rows = _session(owner.data).rows()
    assert project(rows, contract) == project(rows, contract)
    current = _sync(owner, field_id)
    assert (current.sync_state, current.counterpart.value) == (state, value)


def test_an_old_plan_does_not_bring_back_an_edit_that_kn_replaced(owner: Owner) -> None:
    _write(owner, "A")
    owner.row()["name"] = EDIT
    old = owner.plan(_kn(_company(name="A")))
    owner.apply(old)
    (candidate,) = owner.opened[0].candidates
    owner.verdicts[candidate] = Verdict("decision", accepted=False)
    _write(owner, "A")
    before = _session(owner.data).journal.read()
    assert owner.apply(old).claims == 0
    assert _session(owner.data).journal.read() == before
    assert _sync(owner, NAME).sync_state == "in_sync"


def test_a_repeated_apply_of_a_conflict_adds_nothing(owner: Owner) -> None:
    _write(owner, "A")
    owner.row()["name"] = EDIT
    plan = owner.plan(_kn(_company(name="A")))
    owner.apply(plan)
    before = _session(owner.data).journal.read()
    assert owner.apply(plan).claims == 1
    assert _session(owner.data).journal.read() == before
