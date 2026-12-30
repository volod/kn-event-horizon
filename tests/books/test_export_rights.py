"""Run the shared book-rights fixture through the rights-filtered paths that exist today.

Interchange packages pass the same fixture in `tests/interchange/test_package_rights.py`.
The Obsidian export and analytics marts are later tasks; their suites run `check_export` too.
Today's paths here are the book filter calls those exports use, canonical selection for an
audience, the lineage view, and the reviewed SKOS export.
"""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from kn.books.rights import export_evidence, export_proposals, named_audience, reader_audience
from kn.evidence.lineage import evidence_view
from kn.evidence.model import Claim, Evidence
from kn.evidence.ranking import Audience, Context, assess
from kn.identity.model import SourceKey
from kn.semantic.seeds import reviewed_snapshot
from kn.semantic.skos import export_scheme
from tests.books.export_rights import BookCase, Exported, audience_for, check_export
from tests.evidence.fixtures import claim
from tests.evidence.selection_fixtures import RANKS, choose, policy
from tests.identity.lineage_fixtures import MemoryRows
from tests.sample_keys import archive_id

SUBJECT = "kn:0190a5f0-0000-7000-8000-0000000000b1"
EXPORT_KINDS = {"documents", "evidence", "concept", "relation"}


def book_claim(case: BookCase, kn_id: str = SUBJECT) -> Claim:
    """A claim citing the book's first page span, as a future book extraction would write."""
    row = {key: value for key, value in case.evidence[0].items() if key != "evidence_id"}
    row["archive_record_id"] = archive_id(case.source_id)
    return claim(
        kn_id=kn_id,
        source_id=case.source_id,
        record_id=SourceKey(source=case.source_id, key="page-claim").record_id,
        evidence=Evidence.model_validate(row),
        observed_at=row["fetched_at"],
        recorded_at=row["recorded_at"],
    )


def test_the_staged_import_records_each_current_audience(
    book_rights_cases: Sequence[BookCase],
) -> None:
    readers = {"none": set(), "owner": {"owner"}, "shared": {"owner", "shared"}}
    for case in book_rights_cases:
        audience = case.summary["rights"]["export_audience"]
        assert audience == case.rights.audience
        assert readers[audience] == case.review.readers
        assert case.evidence and {row["rights"] for row in case.evidence} == {case.review.licence}


def _filter_export(audience: Audience, cases: Sequence[BookCase]) -> Exported:
    written: dict[str, int] = {}
    excluded: dict[str, int] = {}
    for case in cases:
        evidence = export_evidence(case.evidence, audience)
        proposals = export_proposals(case.proposals, case.review.licence, case.source_id, audience)
        written[case.source_id] = len(evidence.rows) + len(proposals.rows)
        excluded[case.source_id] = sum(
            count
            for kind, count in {**evidence.excluded, **proposals.excluded}.items()
            if kind != "documents"
        )
    return Exported(written, excluded)


def test_the_filter_calls_hold_every_book_rule(book_rights_cases: Sequence[BookCase]) -> None:
    check_export(_filter_export, book_rights_cases)


def test_a_withheld_book_counts_documents_evidence_concepts_and_relations(
    book_rights_cases: Sequence[BookCase],
) -> None:
    local = book_rights_cases[0]
    assert local.review.name == "local-only"
    audience = audience_for("owner", book_rights_cases)
    evidence = export_evidence(local.evidence, audience)
    proposals = export_proposals(local.proposals, local.review.licence, local.source_id, audience)
    assert evidence.rows == () and proposals.rows == ()
    excluded = {**evidence.excluded, **proposals.excluded}
    assert excluded.keys() >= EXPORT_KINDS
    assert excluded["evidence"] == len(local.evidence)
    assert excluded["documents"] == local.summary["documents"] - len(
        local.summary["documents_without_evidence"]
    )
    assert sum(proposals.excluded.values()) == len(local.proposals)
    kinds = Counter(row["kind"] for row in local.proposals)
    assert proposals.excluded == dict(sorted(kinds.items()))


def test_other_sources_pass_the_book_guard_unchanged(book_rights_cases: Sequence[BookCase]) -> None:
    other = claim().evidence.row()
    audience = reader_audience("shared", {}, rights=frozenset({other["rights"]}))
    assert export_evidence([other], audience).rows == (other,)
    assert not export_evidence([other], reader_audience("shared", {}, frozenset())).rows


def _selection_export(audience: Audience, cases: Sequence[BookCase]) -> Exported:
    context = Context(ranks=RANKS, audience=audience)
    written: dict[str, int] = {}
    excluded: dict[str, int] = {}
    for case in cases:
        item = book_claim(case)
        withheld = [found for found in assess([item], policy(), context) if found.exclusion]
        assert all(found.exclusion == "rights" for found in withheld)
        selection = choose([item], context=context)
        written[case.source_id] = int(
            selection is not None and selection.fact.claim_key == item.key
        )
        excluded[case.source_id] = len(withheld)
    return Exported(written, excluded)


def test_canonical_selection_holds_every_book_rule(book_rights_cases: Sequence[BookCase]) -> None:
    check_export(_selection_export, book_rights_cases)


def _lineage_export(audience: Audience, cases: Sequence[BookCase]) -> Exported:
    claims = {case.source_id: book_claim(case) for case in cases}
    view = evidence_view(
        MemoryRows(claims.values()),
        {SUBJECT},
        (SUBJECT,),
        field_id=None,
        audience=audience,
        belongs=lambda _: True,
    )
    shown = Counter(row["source_id"] for row in view.sections["claims"])
    cited = {row["evidence_id"] for row in view.sections["evidence"]}
    assert cited == {claims[source].evidence.key for source in shown}
    excluded = {source: 1 - shown[source] for source in claims}
    assert view.withheld["claims"] == sum(excluded.values())
    return Exported(dict(shown), excluded)


def test_the_lineage_view_holds_every_book_rule(book_rights_cases: Sequence[BookCase]) -> None:
    check_export(_lineage_export, book_rights_cases)


def test_a_restricted_operator_audience_never_receives_a_book(
    book_rights_cases: Sequence[BookCase],
) -> None:
    """`kn lineage --permit local-only` names the class but releases no book."""
    classes = frozenset({"local-only", "redistributable"})
    restricted = _lineage_export(named_audience("auditor", classes), book_rights_cases)
    assert not any(restricted.written.values())
    internal = _lineage_export(named_audience("internal", None), book_rights_cases)
    assert all(internal.written.values()) and not any(internal.excluded.values())


def test_the_reviewed_skos_export_holds_no_book_row(
    book_rights_cases: Sequence[BookCase], tmp_path: Path
) -> None:
    """Book schemes stay staged proposals, so vocabulary exports never read them."""
    schemes = sorted(
        row["id"]
        for row in reviewed_snapshot()["concept_schemes"]
        if row["id"].startswith("space.")
    )
    assert schemes
    book_ids = {row["book_id"] for case in book_rights_cases for row in case.proposals}
    for scheme_id in schemes:
        turtle = Path(str(export_scheme(scheme_id, tmp_path)["path"])).read_text(encoding="ascii")
        assert not [book_id for book_id in book_ids if book_id in turtle]
