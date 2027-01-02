"""The official Figure 9 tree is separate from local products and evidence-backed crosswalks."""

import json
from pathlib import Path

from kn.semantic.seeds import RESOURCES, reviewed_snapshot

PREFIX = "microelectronics.oecd_2024."


def test_official_oecd_scheme_has_only_the_29_publication_nodes() -> None:
    snapshot = reviewed_snapshot()
    scheme = next(row for row in snapshot["concept_schemes"] if row["id"] == PREFIX + "scheme")
    assert scheme["origin"] == "official"
    assert scheme["verification_state"] == "verified"
    assert (
        scheme["source_sha256"]
        == "25f7ec43f76d5fc1ddac65d1a16b179262aa8b68371545eef87ccac384d40083"
    )
    nodes = [row for row in snapshot["concepts"] if row["scheme_id"] == scheme["id"]]
    assert len(nodes) == 29
    assert {row["id"] for row in nodes} == {
        PREFIX + row["code"]
        for row in json.loads((RESOURCES / "oecd_2024.json").read_bytes())["nodes"]
    }
    assert not any(row["id"].startswith(PREFIX + "X") for row in nodes)


def test_figure9_source_labels_and_parent_edges_match_independent_transcription() -> None:
    snapshot = reviewed_snapshot()
    reference = json.loads((Path(__file__).parent / "fixtures/oecd_figure9.json").read_bytes())
    concepts = {row["id"]: row for row in snapshot["concepts"]}
    labels = {(row["term_id"], row["locale"]): row["label"] for row in snapshot["labels"]}
    alternatives = {
        (row["term_id"], row["locale"], row["label"]) for row in snapshot["alternative_labels"]
    }
    assert len(reference) == 29
    assert sum(row["parent_code"] is not None for row in reference) == 25
    for row in reference:
        identifier = PREFIX + row["code"]
        assert concepts[identifier]["parent_id"] == (
            PREFIX + row["parent_code"] if row["parent_code"] else None
        )
        if row["source_label"] == "Others":
            assert labels[identifier, "en"] == "Others (" + row["code"] + ")"
            assert (identifier, "en", "Others") in alternatives
        else:
            assert labels[identifier, "en"] == row["source_label"]
        assert (identifier, "uk") not in labels
