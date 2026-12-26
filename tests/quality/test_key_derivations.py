"""Every hash in production code has a reviewed role, and every derived key an intended kind."""

import re
from pathlib import Path

import pytest

from kn.keys.registry import DIGEST_PATTERN, registry
from kn.quality.key_derivations import INVENTORY, Allowance, problems, read_inventory

ROOT = Path(__file__).parents[2]
CLAIM = Allowance("content_key", ("claim",))


def tree(tmp_path: Path, source: str, module: str = "sample.py") -> Path:
    package = tmp_path / "src/kn"
    package.mkdir(parents=True, exist_ok=True)
    (package / module).write_text(source, encoding="ascii")
    return tmp_path


def test_the_reviewed_inventory_describes_the_code() -> None:
    assert problems(ROOT, read_inventory(ROOT / INVENTORY)) == []


@pytest.mark.parametrize(
    "source",
    [
        "import hashlib\ndef key(v): return hashlib.sha256(v).hexdigest()\n",
        "import hashlib as h\ndef key(v): return h.new('sha256', v)\n",
        "from hashlib import blake2b as mix\ndef key(v): return mix(v)\n",
        "from uuid import uuid5\ndef key(v): return uuid5(v, 'x')\n",
        "from kn.review.model import digest\ndef key(v): return digest(v)\n",
        "from kn.review import model\ndef key(v): return model.digest(v)\n",
        "from kn_ontology.keys import version_digest\ndef key(v): return version_digest(v)\n",
        "from kn.review.model import digest\ndef key(v): return list(map(digest, v))\n",
        "def key(row): return row.payload_sha256[:16]\n",
        "def key(state): return state.hexdigest()[:16]\n",
        "def key(row): return row['payload_sha256'][:16]\n",
        "from kn_ontology.keys import name_digest\ndef key(v): return name_digest(v)\n",
        "import kn_ontology\ndef key(v): return kn_ontology.keys.version_digest(v)\n",
        "import kn_ontology.keys\ndef key(v): return kn_ontology.keys.version_digest(v)\n",
        "import kn_ontology as k\ndef key(v): return k.keys.text_digest(v)\n",
        "from kn.semantic.verification import content_digest\n"
        "def key(v): return content_digest(v, '')\n",
    ],
)
def test_a_new_hash_needs_an_entry(tmp_path: Path, source: str) -> None:
    root = tree(tmp_path, source)
    assert problems(root, {}) == ["kn.sample:key: 1 hash(es), 0 inventory entry(ies)"]
    assert problems(root, {"kn.sample:key": (CLAIM,)}) == []


def test_a_second_hash_in_a_reviewed_function_needs_its_own_entry(tmp_path: Path) -> None:
    source = "from hashlib import sha256\ndef key(v): return sha256(v), sha256(b'x')\n"
    found = problems(tree(tmp_path, source), {"kn.sample:key": (CLAIM,)})
    assert found == ["kn.sample:key: 2 hash(es), 1 inventory entry(ies)"]


def test_an_entry_without_a_hash_is_stale(tmp_path: Path) -> None:
    root = tree(tmp_path, "def key(v): return v\n")
    found = problems(root, {"kn.sample:key": (CLAIM,)})
    assert found == ["kn.sample:key: 0 hash(es), 1 inventory entry(ies)"]


def test_a_read_digest_is_not_a_derivation(tmp_path: Path) -> None:
    source = "def show(row, digest): return row.digest, digest, row.sha256, digest == row.key\n"
    assert problems(tree(tmp_path, source), {}) == []


@pytest.mark.parametrize(
    ("entry", "hint"),
    [
        (Allowance("key"), "registered role"),
        (Allowance("content_key"), "intended kinds"),
        (Allowance("version_digest", ("claim",)), "intended kinds"),
        (Allowance("content_key", ("invented",)), "KN key registry"),
    ],
)
def test_an_entry_states_a_role_and_known_kinds(
    tmp_path: Path, entry: Allowance, hint: str
) -> None:
    root = tree(tmp_path, "from hashlib import sha256\ndef key(v): return sha256(v)\n")
    (found,) = problems(root, {"kn.sample:key": (entry,)})
    assert hint in found


@pytest.mark.parametrize(
    "pattern",
    [
        DIGEST_PATTERN,
        "[a-f0-9]{64}",
        "claim-211[0-9a-f]{9}8[0-9a-f]{3}",
        "x[0-9a-f]{32}",
        "[0-9a-fA-F]{64}",
    ],
)
def test_a_pattern_beside_the_shared_ones_is_refused(tmp_path: Path, pattern: str) -> None:
    found = problems(tree(tmp_path, f"FORM = {pattern!r}\n"), {})
    assert found == ["kn.sample: use the digest and key patterns of kn.keys"]


def test_the_static_source_schema_uses_the_shared_digest_form() -> None:
    """A JSON Schema file cannot import the pattern, so its copies are compared here."""
    text = (ROOT / "src/kn/sources/config/crawler.schema.json").read_text(encoding="ascii")
    copies = re.findall(r'"pattern": "(\^\[0-9a-f\]\{64\}[^"]*)"', text)
    assert len(copies) == 2
    assert {item.replace("(?!\\\\n)", "") for item in copies} == {DIGEST_PATTERN}


def test_every_intended_kind_of_a_stored_key_has_a_producer_or_waits_for_one() -> None:
    """The kinds that no code derives yet are named, so a forgotten producer shows here."""
    derived = {
        kind
        for items in read_inventory(ROOT / INVENTORY).values()
        for item in items
        for kind in item.kinds
    }
    own = {kind.label for kind in registry().kinds if kind.owner == "kn-event-horizon"}
    waiting = own - derived
    # A staged fetch and a scan are cited by name today, and no producer writes space observations.
    assert {"stagedfetch", "booksource"} <= waiting
    assert len(waiting - {"stagedfetch", "booksource"}) == 13
