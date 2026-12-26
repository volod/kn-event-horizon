"""One pinned key space: kn-ontology's core, book-ocr's reviewed manifest and KN's kinds."""

import json
import tomllib
from pathlib import Path

import pytest
from book_ocr.contracts import keys as producer
from kn_ontology.contracts.key_registry import Registry
from kn_ontology.keys import CORE

from kn.keys import registry
from kn.keys.kinds import RECIPES
from kn.keys.recipe import FIRST_CODE, LAST_CODE, OWNER
from tests.keys import oracle

ROOT = Path(__file__).parents[2]
MANIFEST = ROOT / "src/kn/contracts/resources/keys/book-ocr-3.1.0.json"
VECTORS = ROOT / "src/kn/contracts/resources/keys/kn-vectors.json"


def test_the_lock_resolves_to_one_kn_ontology() -> None:
    packages = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
    found = [item for item in packages if item["name"] == "kn-ontology"]
    assert [item["version"] for item in found] == ["3.1.0"]
    dependents = {
        item["name"]
        for item in packages
        if any(row["name"] == "kn-ontology" for row in item.get("dependencies", []))
    }
    assert dependents == {"book-ocr", "kn-event-horizon"}


def test_the_vendored_manifest_is_the_one_the_producer_publishes() -> None:
    assert MANIFEST.read_bytes() == producer.REGISTRY.canonical()
    assert registry.book_ocr_registry().digest == registry.KEY_REGISTRY_SHA256


def test_a_changed_manifest_is_refused() -> None:
    data = MANIFEST.read_bytes()
    with pytest.raises(ValueError, match="unverified registry"):
        Registry.read(data + b"\n", registry.KEY_REGISTRY_SHA256)
    with pytest.raises(ValueError, match="unverified registry"):
        Registry.read(data, "0" * 64)


def test_a_registry_that_differs_from_its_pin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    registry.registry.cache_clear()
    monkeypatch.setattr(registry, "RECIPES", RECIPES[:-1])
    try:
        with pytest.raises(ValueError, match="reviewed snapshot"):
            registry.registry()
    finally:
        registry.registry.cache_clear()


def test_the_key_space_extends_every_producer_kind() -> None:
    merged = registry.key_space().registry
    merged.verify(CORE, CORE.digest)
    merged.verify(producer.REGISTRY, producer.REGISTRY.digest)
    own = {kind.label: kind for kind in merged.kinds if kind.owner == OWNER}
    assert own.keys() == {item.label for item in RECIPES}
    assert all(FIRST_CODE <= kind.code <= LAST_CODE for kind in own.values())
    assert merged.schema_version == "1.1.0"


@pytest.mark.parametrize("label", [item.label for item in RECIPES])
def test_a_second_derivation_gives_every_vector(label: str) -> None:
    kind = next(item for item in registry.registry().kinds if item.label == label)
    vectors = json.loads(VECTORS.read_text(encoding="ascii"))[label]
    assert vectors["negative"]
    for vector in vectors["positive"]:
        fields = json.loads(vector["raw"])
        instant = str(fields[kind.time.member]) if kind.time else None
        assert oracle.key(kind.code, label, fields, instant=instant) == vector["key"]


def test_a_pattern_names_exactly_its_kinds() -> None:
    assert registry.pattern("bdoc") == producer.PART_KEY_PATTERN
    with pytest.raises(ValueError, match="unknown_kind"):
        registry.pattern("no-such-kind")
