"""Native category and tag schemes of one InvenTree instance.

Category and tag primary keys stay the concept codes, so every run of the same instance writes
the same identifiers. Preferred labels keep the instance's names; a repeated name uses the path
string or the tag slug so labels stay unique in the scheme.
"""

from collections import Counter
from collections.abc import Mapping

from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.scope import CATEGORY, TAG
from kn.semantic.structure import Snapshot
from kn.semantic.terms import NATIVE_CODE, normalized_label

ORIGIN = "native"
UNVERIFIED = "unverified"
ACTIVE = "active"
DEPRECATED = "deprecated"
CATEGORIES = "categories"
TAGS = "tags"
SCHEME = "scheme"
_DATASETS = ("namespaces", "namespace_labels", "terms", "labels", "concept_schemes", "concepts")


def namespace_code(instance_id: str, kind: str) -> str:
    return f"inventree_{instance_id.replace('-', '_')}_{kind}"


def namespace_id(source_id: str, kind: str) -> str:
    domain, _, instance = source_id.partition(":")
    return f"{domain}.{namespace_code(instance, kind)}"


def scheme_id(source_id: str, kind: str) -> str:
    return f"{namespace_id(source_id, kind)}.{SCHEME}"


def concept_id(source_id: str, kind: str, key: str) -> str:
    return f"{namespace_id(source_id, kind)}.{key}"


def native_snapshot(collected: Collected, previous: Snapshot | None = None) -> Snapshot:
    """The native schemes of this import, keeping vanished concepts as deprecated."""
    source_id = collected.key.source_id
    snapshot = _empty()
    _scheme(snapshot, source_id, CATEGORIES, "part categories")
    _scheme(snapshot, source_id, TAGS, "tags")
    categories = collected.items.get(CATEGORY, {})
    tags = collected.items.get(TAG, {})
    _categories(snapshot, source_id, categories)
    _tags(snapshot, source_id, tags)
    if previous is not None:
        _retain(snapshot, previous, source_id, categories, tags)
    return snapshot


def tag_index(collected: Collected) -> dict[str, str]:
    """Tag names, compared as labels, to the tag primary key."""
    found: dict[str, str] = {}
    for key, item in collected.items.get(TAG, {}).items():
        name = _text(item.native.get("name"))
        if name:
            found[normalized_label(name)] = key
    return found


def tag_names(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    names = []
    for item in value:
        text = _text(item.get("name") if isinstance(item, Mapping) else item)
        if text:
            names.append(text)
    return tuple(names)


def _empty() -> Snapshot:
    return {name: [] for name in _DATASETS}


def _scheme(snapshot: Snapshot, source_id: str, kind: str, label: str) -> None:
    namespace = namespace_id(source_id, kind)
    scheme = scheme_id(source_id, kind)
    domain, _, instance = source_id.partition(":")
    snapshot["namespaces"].append(
        {
            "id": namespace,
            "domain": domain,
            "code": namespace_code(instance, kind),
            "definition": f"Native InvenTree {label} of instance {instance}.",
        }
    )
    snapshot["namespace_labels"].append(
        {"namespace_id": namespace, "locale": "en", "label": f"{instance} {label}"}
    )
    snapshot["terms"].append(_term(scheme, namespace, SCHEME, "concept_scheme", ACTIVE, None))
    snapshot["labels"].append({"term_id": scheme, "locale": "en", "label": f"{label} scheme"})
    snapshot["concept_schemes"].append(
        {
            "id": scheme,
            "origin": ORIGIN,
            "publisher": None,
            "edition": None,
            "source_uri": None,
            "source_sha256": None,
            "verification_state": UNVERIFIED,
            "verification_reason": "InvenTree instance vocabulary; no publication review",
        }
    )


def _categories(snapshot: Snapshot, source_id: str, items: Mapping[str, Item]) -> None:
    names = Counter(
        normalized_label(name)
        for item in items.values()
        if (name := _text(item.native.get("name")))
    )
    labels = _unique_labels(items, names, "pathstring")
    known = set(items)
    for key, item in sorted(items.items(), key=lambda pair: int(pair[0])):
        name = _text(item.native.get("name"))
        if not name or not NATIVE_CODE.fullmatch(key):
            continue
        label = labels[key]
        parent = item.native.get("parent")
        parent_id = (
            concept_id(source_id, CATEGORIES, str(parent))
            if parent is not None and str(parent) in known
            else None
        )
        description = _text(item.native.get("description"))
        _concept(snapshot, source_id, CATEGORIES, key, label, parent_id, description)


def _unique_labels(items: Mapping[str, Item], names: Counter[str], fallback: str) -> dict[str, str]:
    chosen: dict[str, str] = {}
    for key, item in items.items():
        name = _text(item.native.get("name"))
        if not name:
            continue
        other = _text(item.native.get(fallback)) or name
        chosen[key] = other if names[normalized_label(name)] > 1 else name
    counts = Counter(normalized_label(label) for label in chosen.values())
    return {
        key: label if counts[normalized_label(label)] == 1 else f"{label} ({key})"
        for key, label in chosen.items()
    }


def _tags(snapshot: Snapshot, source_id: str, items: Mapping[str, Item]) -> None:
    names = Counter(
        normalized_label(name)
        for item in items.values()
        if (name := _text(item.native.get("name")))
    )
    labels = _unique_labels(items, names, "slug")
    for key, item in sorted(items.items(), key=lambda pair: int(pair[0])):
        name = _text(item.native.get("name"))
        if not name or not NATIVE_CODE.fullmatch(key):
            continue
        _concept(snapshot, source_id, TAGS, key, labels[key], None, None)


def _concept(
    snapshot: Snapshot,
    source_id: str,
    kind: str,
    key: str,
    label: str,
    parent_id: str | None,
    definition: str | None,
) -> None:
    namespace = namespace_id(source_id, kind)
    identifier = concept_id(source_id, kind, key)
    snapshot["terms"].append(_term(identifier, namespace, key, "concept", ACTIVE, definition))
    snapshot["labels"].append({"term_id": identifier, "locale": "en", "label": label})
    snapshot["concepts"].append(
        {
            "id": identifier,
            "scheme_id": scheme_id(source_id, kind),
            "parent_id": parent_id,
            "replacement_id": None,
        }
    )


def _retain(
    snapshot: Snapshot,
    previous: Snapshot,
    source_id: str,
    categories: Mapping[str, Item],
    tags: Mapping[str, Item],
) -> None:
    live = {CATEGORIES: set(categories), TAGS: set(tags)}
    present = {row["id"] for row in snapshot["terms"]}
    labels = {(row["term_id"], row["locale"]): row for row in previous.get("labels", [])}
    concepts = {row["id"]: row for row in previous.get("concepts", [])}
    for row in previous.get("terms", []):
        kind = _kind_of(row["namespace_id"], source_id)
        if kind is None or row["id"] in present or row["kind"] != "concept":
            continue
        if row["code"] in live[kind]:
            continue
        snapshot["terms"].append({**row, "status": DEPRECATED})
        if label := labels.get((row["id"], "en")):
            snapshot["labels"].append(label)
        if concept := concepts.get(row["id"]):
            snapshot["concepts"].append(concept)


def _kind_of(namespace: str, source_id: str) -> str | None:
    for kind in (CATEGORIES, TAGS):
        if namespace == namespace_id(source_id, kind):
            return kind
    return None


def _term(
    identifier: str, namespace: str, code: str, kind: str, status: str, definition: str | None
) -> dict[str, str | None]:
    return {
        "id": identifier,
        "namespace_id": namespace,
        "code": code,
        "kind": kind,
        "status": status,
        "definition": definition,
    }


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None
