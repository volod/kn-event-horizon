"""Rows of one import's analyst crosswalks, native tags and classification tags."""

import logging
from collections.abc import Mapping

from kn.contracts.diagnostics import ContractError
from kn.evidence.model import Evidence
from kn.interchange.inventree.capture import RIGHTS
from kn.interchange.inventree.crosswalks import Crosswalk
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.matched import Matched
from kn.interchange.inventree.imports.native import (
    CATEGORIES,
    ORIGIN,
    TAGS,
    concept_id,
    namespace_id,
    tag_index,
    tag_names,
)
from kn.interchange.inventree.imports.scope import CATEGORY, PART, SUPPLIER_PART
from kn.semantic.structure import Snapshot
from kn.semantic.terms import normalized_label

_LOG = logging.getLogger(__name__)
TAG_METHOD = "InvenTree tag"
CLASS_METHOD = "reviewed analyst crosswalk"
UNREVIEWED = "unreviewed"
CROSSWALK = "analyst_crosswalk"
ASSIGN = "assign"
CLASSIFY = "class"
MAP = "crosswalk"


def assignments(
    collected: Collected,
    matched: Matched,
    crosswalks: tuple[Crosswalk, ...],
    adapter_digest: str,
    native: Snapshot,
    previous: Snapshot,
) -> tuple[Snapshot, list[Evidence]]:
    extra: Snapshot = {"terms": [], "concept_mappings": [], "entity_tags": []}
    evidence: list[Evidence] = []
    known = {row["id"] for row in native["concepts"]}
    targets = _classification_concepts(previous)
    paths = _paths(collected)
    for item in crosswalks:
        _apply_crosswalk(
            extra, evidence, collected, matched, item, paths, known, targets, adapter_digest
        )
    tags = tag_index(collected)
    source_id = collected.key.source_id
    _object_tags(extra, evidence, collected, matched, PART, tags, source_id, known, adapter_digest)
    _object_tags(
        extra, evidence, collected, matched, SUPPLIER_PART, tags, source_id, known, adapter_digest
    )
    return extra, evidence


def _apply_crosswalk(
    extra: Snapshot,
    evidence: list[Evidence],
    collected: Collected,
    matched: Matched,
    item: Crosswalk,
    paths: Mapping[str, str],
    known: set[str],
    targets: set[str],
    adapter_digest: str,
) -> None:
    category = paths.get(item.pathstring)
    source_id = collected.key.source_id
    native_id = None if category is None else concept_id(source_id, CATEGORIES, category)
    if category is None or native_id not in known:
        _LOG.warning(
            "reviewed crosswalk %r of %s names no listed category; it classifies nothing",
            item.pathstring,
            source_id,
        )
        return
    if item.target_id not in targets:
        raise ContractError(
            ("crosswalks", item.pathstring),
            "crosswalk",
            "map to a stored concept of a KN classification scheme",
        )
    native = collected.items[CATEGORY][category]
    proof = _evidence(native, source_id, f"{native.pointer}/pathstring", adapter_digest)
    evidence.append(proof)
    identifier = f"{namespace_id(source_id, CATEGORIES)}.{MAP}.{category}"
    extra["terms"].append(
        _term(identifier, namespace_id(source_id, CATEGORIES), f"{MAP}.{category}")
    )
    extra["concept_mappings"].append(
        {
            "id": identifier,
            "source_id": native_id,
            "target_id": item.target_id,
            "mapping_type": CROSSWALK,
            "method": item.method,
            "evidence_id": proof.key,
        }
    )
    _classified(extra, evidence, collected, matched, category, item.target_id, adapter_digest)


def _classified(
    extra: Snapshot,
    evidence: list[Evidence],
    collected: Collected,
    matched: Matched,
    category: str,
    target: str,
    adapter_digest: str,
) -> None:
    source_id = collected.key.source_id
    for key, item in collected.items.get(PART, {}).items():
        found = matched.objects.get((PART, key))
        if found is None or str(item.native.get("category")) != category:
            continue
        _tag(
            extra,
            evidence,
            source_id,
            item,
            found.kn_id,
            target,
            f"{CLASSIFY}.{key}.{category}",
            CLASS_METHOD,
            adapter_digest,
            f"{item.pointer}/category",
        )


def _object_tags(
    extra: Snapshot,
    evidence: list[Evidence],
    collected: Collected,
    matched: Matched,
    resource: str,
    tags: Mapping[str, str],
    source_id: str,
    known: set[str],
    adapter_digest: str,
) -> None:
    for key, item in collected.items.get(resource, {}).items():
        found = matched.objects.get((resource, key))
        if found is None:
            continue
        for name in tag_names(item.native.get("tags")):
            tag_key = tags.get(normalized_label(name))
            concept = None if tag_key is None else concept_id(source_id, TAGS, tag_key)
            if concept is None or concept not in known:
                continue
            _tag(
                extra,
                evidence,
                source_id,
                item,
                found.kn_id,
                concept,
                f"{ASSIGN}.{resource}.{key}.{tag_key}",
                TAG_METHOD,
                adapter_digest,
                f"{item.pointer}/tags",
            )


def _tag(
    extra: Snapshot,
    evidence: list[Evidence],
    source_id: str,
    item: Item,
    entity_id: str,
    concept: str,
    code: str,
    method: str,
    adapter_digest: str,
    locator: str,
) -> None:
    proof = _evidence(item, source_id, locator, adapter_digest)
    evidence.append(proof)
    identifier = f"{namespace_id(source_id, TAGS)}.{code}"
    extra["terms"].append(_term(identifier, namespace_id(source_id, TAGS), code, "entity_tag"))
    extra["entity_tags"].append(
        {
            "id": identifier,
            "entity_id": entity_id,
            "concept_id": concept,
            "method": method,
            "evidence_id": proof.key,
            "verification_state": UNREVIEWED,
            "valid_from": None,
            "valid_to": None,
        }
    )


def _evidence(item: Item, source_id: str, locator: str, adapter_digest: str) -> Evidence:
    capture = item.capture
    return Evidence(
        source_id=source_id,
        fetch_id=capture.fetch_id,
        archive_record_id=capture.record_id,
        origin_uri=capture.origin_uri,
        fetched_at=capture.fetched_at,
        locator_kind="json_pointer",
        locator=locator or "/",
        rights=RIGHTS,
        code_digest=capture.code_sha256,
        contract_digest=adapter_digest,
        recorded_at=capture.fetched_at,
    )


def _classification_concepts(previous: Snapshot) -> set[str]:
    """Stored concepts of KN classification schemes: any origin except a source's own `native`."""
    native = {row["id"] for row in previous.get("concept_schemes", []) if row["origin"] == ORIGIN}
    return {row["id"] for row in previous.get("concepts", []) if row["scheme_id"] not in native}


def _paths(collected: Collected) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, item in collected.items.get(CATEGORY, {}).items():
        path = item.native.get("pathstring")
        if isinstance(path, str) and path.strip():
            found[path] = key
    return found


def _term(
    identifier: str, namespace: str, code: str, kind: str = "concept_mapping"
) -> dict[str, str | None]:
    return {
        "id": identifier,
        "namespace_id": namespace,
        "code": code,
        "kind": kind,
        "status": "active",
        "definition": None,
    }
