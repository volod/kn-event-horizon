"""Entity tags: what the source records of an object classify it as, each with its evidence."""

from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.evidence.lineage import SqlEvidenceRows
from kn.evidence.ranking import Audience
from kn.evidence.records import Time
from kn.evidence.store import evidence_tables
from kn.evidence.values import ConceptValue, TextValue
from kn.identity import store
from kn.identity.events import event
from kn.identity.journal import Journal, LockedJournal
from kn.identity.lineage import lineage
from kn.identity.model import Assignment, Link, Merge, SourceKey, Split
from kn.identity.tracking.delivery import SetItem, SetStatement
from kn.review.facts import refresh
from kn.semantic import seed_loader
from kn.semantic.classification import tag_table
from kn.semantic.structure import Snapshot
from tests.integration.stated_records import organization, stated
from tests.integration.stated_source import CONTRACT, MINTED, delivery, evidence_rows, ready_source
from tests.integration.test_identity_effects import THIRD, TWIN, _change
from tests.integration.withdrawal_cases import Pages, day
from tests.interchange.builders import ORG
from tests.organization_roles import DISTRIBUTOR, FINANCE_COMPANY, MANUFACTURER, PUBLISHER, ROLE

MAKER, JOURNAL, BANK = "space:maker", "space:journal", "space:bank"
# A scheme that no code and no contract names.
NICHE = "core.fixture_niches"
NICHE_FIELD = f"classification.{NICHE}.scheme"

type Tag = tuple[str, str]


class Classified:
    """An organization and its twin, which several sources classify in records of their own."""

    def __init__(self, pages: Pages) -> None:
        self.pages = pages
        self.source = pages.source
        self.connection = pages.connection
        self.source.load({**organization(CONTRACT), "kn_id": TWIN, "fields": []})

    def state(
        self,
        number: int,
        source: str,
        concepts: Collection[str],
        kn_id: str = ORG,
        field: str = ROLE,
        **reading: Any,
    ) -> None:
        """One page of a source that names every classification it knows for the object."""
        record = SourceKey(source=source, key=kn_id)
        self._link(record, kn_id)
        name = stated("organization.name", "Example", at=day(number))
        page = delivery(
            {**organization(CONTRACT), "fields": [name]}, "", self._capture(number, source)
        )
        held = SetStatement(
            field_id=field,
            locator="/roles",
            items=tuple(
                SetItem(value=_value(code), locator=f"/roles/{place}", **reading)
                for place, code in enumerate(concepts)
            ),
        )
        changes = {"record": record, "parent": None, "statements": (), "sets": (held,)}
        self.source.deliver(page.model_copy(update=changes))

    def _capture(self, number: int, source: str) -> str:
        return self.pages.capture(number, source.partition(":")[2])

    def _link(self, record: SourceKey, kn_id: str) -> None:
        def append(locked: LockedJournal) -> None:
            if locked.state.link_owner(record) is None:
                locked.append(
                    event(
                        Link(record=record, kn_id=kn_id, method="existing_link"),
                        previous=locked.head,
                        occurred_at=MINTED,
                        actor="fixture",
                        reason="Fixture identity",
                        evidence="archive:fixture",
                    )
                )

        store.apply(self.connection, Journal(self.source.data), append)

    def rows(self) -> list[dict[str, Any]]:
        table = tag_table()
        query = sa.select(table).order_by(*table.primary_key.columns)
        return [dict(row) for row in self.connection.execute(query).mappings()]

    def tags(self, kn_id: str = ORG) -> list[Tag]:
        """The source and the concept of each tag of an object."""
        records = {key.record_id: key for key in Journal(self.source.data).state().records.values()}
        return sorted(
            (records[row["record_id"]].source, row["concept_id"])
            for row in self.rows()
            if row["entity_id"] == kn_id
        )

    def rebuilds_alike(self) -> None:
        stored = self.rows()
        self.source.rebuilds_give(evidence_rows(self.connection))
        assert self.rows() == stored


@pytest.fixture
def classified(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Classified:
    return Classified(Pages(ready_source(seeded_connection, monkeypatch, tmp_path)))


def _value(code: str) -> ConceptValue | TextValue:
    """A mapped concept, or the native code that no mapping knows."""
    return ConceptValue(concept=code) if "." in code else TextValue(text=code, language="zxx")


def _three_roles(classified: Classified) -> None:
    classified.state(1, MAKER, [MANUFACTURER])
    classified.state(2, JOURNAL, [PUBLISHER])
    classified.state(3, BANK, [FINANCE_COMPANY])


def _lineage(
    classified: Classified, audience: Audience | None = None, field_id: str | None = None
) -> dict[str, Any]:
    state, rows = Journal(classified.source.data).state(), SqlEvidenceRows(classified.connection)
    return lineage(state, rows, ORG, audience=audience, field_id=field_id)


def test_three_sources_give_one_object_three_roles_with_their_evidence(
    classified: Classified,
) -> None:
    _three_roles(classified)
    assert classified.tags() == [
        (BANK, FINANCE_COMPANY),
        (JOURNAL, PUBLISHER),
        (MAKER, MANUFACTURER),
    ]
    evidence = evidence_tables()["evidence_records"]
    sources = {
        row["evidence_id"]: row["source_id"]
        for row in classified.connection.execute(sa.select(evidence)).mappings()
    }
    found = {row["concept_id"]: sources[row["evidence_id"]] for row in classified.rows()}
    assert found == {MANUFACTURER: MAKER, PUBLISHER: JOURNAL, FINANCE_COMPANY: BANK}
    view = _lineage(classified)
    cited = {row["evidence_id"]: row["source_id"] for row in view["evidence"]}
    shown = {row["concept_id"]: cited[row["evidence_id"]] for row in view["classifications"]}
    assert shown == found
    hidden = _lineage(classified, Audience(name="shared", rights=frozenset({"CC-BY-4.0"})))
    assert hidden["classifications"] == [] and hidden["withheld"]["classifications"] == 3
    assert len(_lineage(classified, field_id=ROLE)["classifications"]) == 3
    assert _lineage(classified, field_id="organization.name")["classifications"] == []
    classified.rebuilds_alike()


def test_a_source_that_stops_or_withdraws_a_role_changes_only_that_role(
    classified: Classified,
) -> None:
    _three_roles(classified)
    classified.state(4, MAKER, [MANUFACTURER, DISTRIBUTOR])
    kept = [(BANK, FINANCE_COMPANY), (JOURNAL, PUBLISHER)]
    assert classified.tags() == [*kept, (MAKER, DISTRIBUTOR), (MAKER, MANUFACTURER)]
    classified.state(5, MAKER, [DISTRIBUTOR])
    assert classified.tags() == [*kept, (MAKER, DISTRIBUTOR)]
    classified.pages.withdraw((2, "journal"))
    assert classified.tags() == [(BANK, FINANCE_COMPANY), (MAKER, DISTRIBUTOR)]
    classified.state(6, BANK, [])
    assert classified.tags() == [(MAKER, DISTRIBUTOR)]
    classified.rebuilds_alike()


def test_a_late_page_and_another_source_leave_a_current_role(classified: Classified) -> None:
    classified.state(3, MAKER, [MANUFACTURER])
    classified.state(4, BANK, [MANUFACTURER])
    classified.state(2, MAKER, [DISTRIBUTOR])
    assert classified.tags() == [(BANK, MANUFACTURER), (MAKER, MANUFACTURER)]
    classified.state(5, BANK, [])
    assert classified.tags() == [(MAKER, MANUFACTURER)]
    classified.rebuilds_alike()


def test_a_role_that_ended_keeps_its_validity(classified: Classified) -> None:
    starts, ends = datetime(2020, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)
    times = {
        "valid_from": Time(at=starts, precision="day"),
        "valid_to": Time(at=ends, precision="day"),
    }
    classified.state(1, MAKER, [MANUFACTURER], **times)
    (row,) = classified.rows()
    assert (row["valid_from"], row["valid_to"]) == (starts, ends)
    classified.rebuilds_alike()


def test_an_unknown_role_is_counted_and_creates_no_term(
    classified: Classified, caplog: pytest.LogCaptureFixture
) -> None:
    terms = sa.text("SELECT count(*) FROM semantic.terms")
    before = classified.connection.scalar(terms)
    other_scheme = "space.organization_roles.scheme"
    classified.state(1, MAKER, [MANUFACTURER, "ACQ-77", "core.organization_roles.unheard_of"])
    classified.state(2, BANK, [other_scheme.replace("scheme", "launch_provider")])
    classified.state(3, JOURNAL, [PUBLISHER], conditions={"region": "EU"})
    assert classified.tags() == [(MAKER, MANUFACTURER)]
    assert classified.connection.scalar(terms) == before
    unplaced = refresh(
        classified.connection, Journal(classified.source.data), registered_contracts()
    )
    assert unplaced.classifications == 4
    reports = [item.message for item in caplog.records if "classification_unknown" in item.message]
    assert reports and not any("ACQ-77" in item for item in reports)
    classified.rebuilds_alike()


def test_a_new_role_and_a_second_scheme_need_only_vocabulary_rows(
    classified: Classified, monkeypatch: pytest.MonkeyPatch
) -> None:
    reviewed = seed_loader.reviewed_snapshot
    auditor = "core.organization_roles.auditor"
    added = _vocabulary("core.organization_roles", {"auditor": auditor}, scheme=False)
    niche = _vocabulary(NICHE, {"metrology": f"{NICHE}.metrology"}, scheme=True)

    def extended() -> Snapshot:
        found = reviewed()
        return {
            name: [*found.get(name, []), *added.get(name, []), *niche.get(name, [])]
            for name in {*found, *added, *niche}
        }

    monkeypatch.setattr(seed_loader, "reviewed_snapshot", extended)
    seed_loader.load_reviewed_seeds(classified.connection)
    classified.state(1, MAKER, [MANUFACTURER, auditor])
    classified.state(2, JOURNAL, [f"{NICHE}.metrology"], field=NICHE_FIELD)
    assert classified.tags() == [
        (JOURNAL, f"{NICHE}.metrology"),
        (MAKER, auditor),
        (MAKER, MANUFACTURER),
    ]
    classified.rebuilds_alike()


def test_a_merge_keeps_the_roles_of_both_objects(classified: Classified) -> None:
    classified.state(1, MAKER, [MANUFACTURER])
    classified.state(2, BANK, [FINANCE_COMPANY, MANUFACTURER], TWIN)
    _change(classified.source, Merge(kn_id=TWIN, survivor=ORG))
    both = [(BANK, FINANCE_COMPANY), (BANK, MANUFACTURER), (MAKER, MANUFACTURER)]
    assert classified.tags() == both and classified.tags(TWIN) == []
    # A later page of the record still names the object that it was linked to.
    classified.state(3, BANK, [FINANCE_COMPANY], TWIN)
    assert classified.tags() == [(BANK, FINANCE_COMPANY), (MAKER, MANUFACTURER)]
    classified.rebuilds_alike()


def test_a_split_gives_each_successor_the_roles_that_its_records_state(
    classified: Classified,
) -> None:
    classified.source.load({**organization(CONTRACT), "kn_id": THIRD, "fields": []})
    classified.state(1, MAKER, [MANUFACTURER, DISTRIBUTOR])
    classified.state(2, BANK, [FINANCE_COMPANY])
    owned = Journal(classified.source.data).state().owned(ORG)
    given = tuple(
        Assignment(item_id=key, successor=THIRD if BANK in str(held.event.payload) else TWIN)
        for key, held in owned.items()
    )
    _change(classified.source, Split(kn_id=ORG, successors=(TWIN, THIRD), assignments=given))
    assert classified.tags() == []
    assert classified.tags(TWIN) == [(MAKER, DISTRIBUTOR), (MAKER, MANUFACTURER)]
    assert classified.tags(THIRD) == [(BANK, FINANCE_COMPANY)]
    classified.rebuilds_alike()


def _vocabulary(namespace: str, concepts: dict[str, str], *, scheme: bool) -> Snapshot:
    """The rows of some concepts, with their namespace and scheme when these are new."""
    scheme_id = f"{namespace}.scheme"
    named = {**({"scheme": scheme_id} if scheme else {}), **concepts}
    rows: Snapshot = {
        "terms": [
            {
                "id": key,
                "namespace_id": namespace,
                "code": code,
                "kind": "concept_scheme" if key == scheme_id else "concept",
                "status": "active",
                "definition": f"Fixture {code}",
            }
            for code, key in named.items()
        ],
        "labels": [
            {"term_id": key, "locale": "en", "label": f"Fixture {code}"}
            for code, key in named.items()
        ],
        "concepts": [
            {"id": key, "scheme_id": scheme_id, "parent_id": None} for key in concepts.values()
        ],
    }
    if scheme:
        rows["namespaces"] = [
            {
                "id": namespace,
                "domain": "core",
                "code": namespace.partition(".")[2],
                "definition": "F",
            }
        ]
        rows["namespace_labels"] = [{"namespace_id": namespace, "locale": "en", "label": "Fixture"}]
        rows["concept_schemes"] = [
            {
                "id": scheme_id,
                "origin": "kb_extension",
                "verification_state": "unverified",
                "verification_reason": "Fixture",
            }
        ]
    return rows
