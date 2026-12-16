"""Valid fixtures for every supply class round-trip through the compiled schemas."""

import hashlib
from pathlib import Path

from kn.contracts.document import parse_json
from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.interchange import document_name, load, validate
from tests.interchange.builders import examples

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "interchange" / "0.1.0"


def test_fixtures_match_the_builders_and_validate() -> None:
    contract = load(ROOT)
    built = examples(contract)
    assert {path.name for path in FIXTURES.iterdir()} == set(built)
    for name, (schema, document) in built.items():
        text = (FIXTURES / name).read_text(encoding="ascii")
        assert text == artifact_json(document)
        parsed = parse_json(text)
        assert parsed == document
        validate(parsed, schema, contract)
        if "class" in document:
            assert document_name(contract, document["class"]) == schema


def test_manifest_hashes_cover_the_canonical_preimage_and_loss_report() -> None:
    contract = load(ROOT)
    built = examples(contract)
    full = built["manifest-full.json"][1]
    loss = built["loss-report.json"][1]
    digest = hashlib.sha256(artifact_json(loss).encode("ascii")).hexdigest()
    assert full["loss_report_sha256"] == digest
    by_class = {
        document["class"]: document for _, document in built.values() if "class" in document
    }
    for entry in full["files"]:
        payload = (canonical(by_class[entry["class"]]) + "\n").encode("ascii")
        assert entry["sha256"] == hashlib.sha256(payload).hexdigest()
        assert entry["count"] == 1
    assert full["counts"] == {"files": len(full["files"]), "records": len(full["files"])}
    empty = built["manifest-empty.json"][1]
    assert empty["files"] == []
    assert empty["watermark"] is None
    assert built["manifest-delta.json"][1]["watermark"]
