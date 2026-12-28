"""Import the pinned book-ocr fixture package: evidence, classification, rights, idempotency."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from kn.books import import_book_package
from kn.books.contract import PINNED_CONTRACTS
from kn.books.locators import parse_locator
from kn.books.package import read_book_package
from kn.engine.packages.files import PackageError
from kn.instants import utc
from kn.sources.config.schema import CrawlerConfigError
from tests.books.conftest import (
    refusal,
    rewrite_document,
    rewrite_member,
    write_source,
    zip_of,
)

STATUSES = {"accepted", "duplicate", "needs_mapping", "rejected"}


def test_the_fixture_imports_with_page_and_span_evidence(
    fixture_zip: Path, source: Path, tmp_path: Path
) -> None:
    result = import_book_package(fixture_zip, source, tmp_path / "data")
    assert result["status"] == "success"
    assert result["documents"] == 5
    assert result["documents_without_evidence"] == []
    report = Path(result["report"]).parent
    evidence = json.loads((report / "evidence.json").read_bytes())
    captured = utc(result["package"]["captured_at"]).isoformat().replace("+00:00", "Z")
    assert len(evidence) == result["evidence"] > 0
    for row in evidence:
        span = parse_locator(row["locator"])
        assert row["locator_kind"] == "page"
        assert 1 <= span.page <= result["package"]["source"]["page_count"]
        assert 0 <= span.start < span.end
        assert row["origin_uri"] == f"urn:sha256:{result['package']['source']['sha256']}"
        assert row["excerpt"] is None
        assert row["rights"] == "local-only"
        assert row["fetched_at"] == row["recorded_at"] == captured
        assert row["code_digest"] == result["code_digest"]
        assert row["contract_digest"] == PINNED_CONTRACTS["llb.pdf-citations"][1]
    assert len({parse_locator(row["locator"]).doc_id for row in evidence}) == 5


def test_every_proposal_is_classified_with_a_reason(
    fixture_zip: Path, source: Path, tmp_path: Path
) -> None:
    result = import_book_package(fixture_zip, source, tmp_path / "data")
    reconciliation = json.loads(Path(result["report"]).read_bytes())
    rows = reconciliation["rows"]
    assert {row["kind"] for row in rows} == {"concept", "entity", "proposal", "mapping", "relation"}
    for row in rows:
        assert row["status"] in STATUSES
        assert row["reason"].strip()
        assert row["book_id"].startswith(f"book-ocr:{result['package']['source']['sha256']}:")
    assert {row["status"] for row in rows if row["kind"] in {"mapping", "relation"}} <= {
        "needs_mapping",
        "rejected",
        "duplicate",
    }
    assert all(row["term_id"] for row in rows if row["kind"] == "concept")
    assert reconciliation["scheme"]["origin"] == "native"
    assert reconciliation["scheme"]["verification"] == "unverified"
    marked = [row for row in rows if "{{book-ocr-marker:" in row["label"]]
    assert marked and all(row["status"] == "rejected" for row in marked)


def test_an_unchanged_package_is_not_modified_in_either_form(
    fixture_zip: Path, package_dir: Path, source: Path, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    first = import_book_package(fixture_zip, source, data)
    again = import_book_package(fixture_zip, source, data)
    directory = import_book_package(package_dir, source, data)
    rebuilt = import_book_package(zip_of(package_dir, tmp_path / "rebuilt.zip"), source, data)
    # A common archiver adds an entry for each folder.
    archived = Path(shutil.make_archive(str(tmp_path / "archived"), "zip", package_dir))
    with zipfile.ZipFile(archived) as archive:
        assert any(entry.is_dir() for entry in archive.infolist())
    folders = import_book_package(archived, source, data)
    assert first["status"] == "success"
    assert {again["status"], directory["status"], rebuilt["status"], folders["status"]} == {
        "not_modified"
    }
    assert again["import_key"] == first["import_key"] == rebuilt["import_key"]


def test_a_changed_configuration_imports_again(
    fixture_zip: Path, source: Path, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    import_book_package(fixture_zip, source, data)
    other = write_source(tmp_path / "other", rights__reviewer="second-reviewer")
    assert import_book_package(fixture_zip, other, data)["status"] == "success"


def test_local_only_has_no_export_audience(fixture_zip: Path, source: Path, tmp_path: Path) -> None:
    result = import_book_package(fixture_zip, source, tmp_path / "data")
    assert result["rights"] == {
        "licence": "local-only",
        "export_policy": "forbidden",
        "export_audience": "none",
    }


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"rights__licence": "redistributable"}, "licence_mismatch"),
        (
            {
                "rights__export_policy": "permitted",
                "raw": {"format": "blob", "retention_days": 3650, "redistribution": "permitted"},
            },
            "rights_exceed_licence",
        ),
    ],
)
def test_rights_wider_than_the_declared_class_are_refused(
    fixture_zip: Path, tmp_path: Path, changes: dict[str, object], reason: str
) -> None:
    source = write_source(tmp_path / "source", **changes)
    with pytest.raises(PackageError) as error:
        import_book_package(fixture_zip, source, tmp_path / "data")
    assert error.value.code == reason
    assert not (tmp_path / "data").exists()


def test_a_member_whose_digest_disagrees_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    (package_dir / "review/summary.json").write_bytes(b"{}")
    with pytest.raises(PackageError) as error:
        import_book_package(package_dir, source, tmp_path / "data")
    assert (error.value.code, error.value.member) == ("member_digest", "review/summary.json")


def test_an_undeclared_marker_is_refused(package_dir: Path, source: Path, tmp_path: Path) -> None:
    document = next((package_dir / "corpus").glob("*.md"))
    text = document.read_text(encoding="utf-8")
    rewrite_document(
        package_dir,
        f"corpus/{document.name}",
        (text + "{{book-ocr-marker:unresolved:p0001-b0001:0-1}}").encode(),
    )
    with pytest.raises(PackageError) as error:
        import_book_package(package_dir, source, tmp_path / "data")
    assert error.value.code == "undeclared_marker"


def test_a_skos_copy_that_drops_a_concept_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    turtle = (package_dir / "ontology/book.ttl").read_text(encoding="utf-8")
    first = next(line for line in turtle.splitlines() if line.endswith("a skos:Concept ."))
    rewrite_member(package_dir, "ontology/book.ttl", turtle.replace(first + "\n", "").encode())
    with pytest.raises(PackageError) as error:
        import_book_package(package_dir, source, tmp_path / "data")
    assert error.value.code == "skos_mismatch"


@pytest.mark.parametrize(
    "pattern",
    [
        "ontology/ontology.json",
        "ontology/mappings.json",
        "ontology/graph.json",
        "review/summary.json",
        "corpus/*.metadata.json",
        "corpus/scan-condition-*.json",
        "ontology/book.ttl",
    ],
)
def test_a_member_with_another_class_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, pattern: str
) -> None:
    member = sorted(package_dir.glob(pattern))[0]
    name = member.relative_to(package_dir).as_posix()
    if member.suffix == ".ttl":
        text = member.read_text(encoding="utf-8")
        assert '"local-only"' in text
        rewrite_member(
            package_dir, name, text.replace('"local-only"', '"redistributable"').encode()
        )
    else:
        record = json.loads(member.read_bytes())
        record["licence"] = "redistributable"
        rewrite_member(package_dir, name, json.dumps(record).encode())
    assert refusal(package_dir, source, tmp_path) == ("member_licence", name)


def test_an_unreviewed_contract_is_refused(package_dir: Path, source: Path, tmp_path: Path) -> None:
    manifest = json.loads((package_dir / "manifest.json").read_bytes())
    manifest["contracts"][0]["sha256"] = "0" * 64
    (package_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PackageError) as error:
        import_book_package(package_dir, source, tmp_path / "data")
    assert error.value.code == "contract_drift"


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"approval": {"state": "candidate"}}, "enabledState"),
        (
            {"parse__entry_point": "kn.domains.space.satcom.package:read_package"},
            "parserUnavailable",
        ),
        ({"parse__schema_fingerprint": "0" * 64}, "unsupportedProfile"),
        ({"cursor": {"strategy": "window", "backfill_namespace": "history"}}, None),
    ],
)
def test_a_source_that_is_not_a_reviewed_book_profile_is_refused(
    fixture_zip: Path, tmp_path: Path, changes: dict[str, object], rule: str | None
) -> None:
    source = write_source(tmp_path / "source", **changes)
    with pytest.raises(CrawlerConfigError) as error:
        import_book_package(fixture_zip, source, tmp_path / "data")
    if rule is not None:
        assert error.value.diagnostic()["rule"] == rule


def test_a_parser_that_is_not_the_package_adapter_is_refused(
    fixture_zip: Path, source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("kn.domains.space.books.parse", read_book_package)
    with pytest.raises(CrawlerConfigError) as error:
        import_book_package(fixture_zip, source, tmp_path / "data")
    assert error.value.diagnostic()["rule"] == "parserUnavailable"


@pytest.mark.parametrize("content", ['{"snapshot_identity": "short"}', "[]", "{", ""])
def test_a_changed_stored_result_is_refused_with_its_file(
    fixture_zip: Path, source: Path, tmp_path: Path, content: str
) -> None:
    data = tmp_path / "data"
    import_book_package(fixture_zip, source, data)
    (stored,) = data.rglob("import.json")
    stored.write_text(content, encoding="ascii")

    with pytest.raises(PackageError) as error:
        import_book_package(fixture_zip, source, data)

    assert error.value.code == "stored_result"
    assert stored.read_text(encoding="ascii") == content
