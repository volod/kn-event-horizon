"""The interchange package follows the shared book export fixture."""

from kn.evidence.ranking import Audience
from kn.interchange.export import build_package
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.select import select
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.books.export_rights import BookCase, Exported, check_export
from tests.interchange.builders import ORG, attribute, evident, held, provenance

_AS_OF = "2026-06-15T00:00:00Z"


def test_the_package_holds_every_book_rule(book_rights_cases: tuple[BookCase, ...]) -> None:
    check_export(_export, book_rights_cases)


def _export(audience: Audience, cases: tuple[BookCase, ...] | list[BookCase]) -> Exported:
    snapshot = _books(cases)
    contract = load(discover_project_root())
    payload = build_package(snapshot, contract, audience, producer_instance_id="books")
    chosen = select(snapshot, contract, audience)
    written, excluded = chosen.written_sources, chosen.excluded_sources
    for index, case in enumerate(cases, start=1):
        present = case.source_id.encode("ascii") in payload
        assert (f'"BOOK-{index}"'.encode() in payload) is present
        assert present is bool(written.get(case.source_id, 0))
    return Exported(written, excluded)


def _books(cases: tuple[BookCase, ...] | list[BookCase]) -> Snapshot:
    """Each book names one part and describes it."""
    contract, objects = load(discover_project_root()), []
    for index, case in enumerate(cases, start=1):
        objects.append(
            ObjectSnapshot(
                kn_id=f"kn:019b76da-a800-7000-8000-0000000000c{index}",
                class_id="core.manufacturer_part",
                classes=(held("core.manufacturer_part"),),
                state="active",
                attributes=tuple(
                    evident(value, str(case.evidence[0]["rights"]), case.source_id)
                    for value in (
                        attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
                        attribute(contract, "core.manufacturer_part", "part.mpn", f"BOOK-{index}"),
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
