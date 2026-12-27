"""Preserve same-producer KN IDs and apply retire or an authoritative merge."""

from datetime import datetime
from typing import Any

from kn.contracts.model import canonical
from kn.engine.references import stated_object
from kn.identity.events import event
from kn.identity.journal import LockedJournal
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.matching.registry import anchor
from kn.identity.model import Identifier, Link, Merge, Mint, Retire, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_model import ACTOR, IDENTITY_AT, PACKAGE_SOURCE_ID
from kn.interchange.model import InterchangeContract
from kn.keys.registry import derive
from kn.quality.project_root import discover_project_root
from kn.review.model import digest

UNKNOWN_OBJECT = "name an object of this package or of an earlier import"


def load_profiles() -> dict[str, Profile]:
    """Match profiles keyed by entity class."""
    root = discover_project_root() / "contracts" / "core" / "identity" / "match-profiles"
    found: dict[str, Profile] = {}
    for path in sorted(root.glob("*.json")):
        profile = Profile.model_validate_json(path.read_text(encoding="utf-8"))
        found[profile.entity_class] = profile
    return found


def require_profile(profiles: dict[str, Profile], class_id: str) -> Profile:
    found = profiles.get(class_id)
    if found is None:
        raise InterchangeError(
            [problem(("class",), "reference", "use a class with an identity profile")]
        )
    return found


def object_source(producer: str, kn_id: str) -> SourceKey:
    return SourceKey(source=PACKAGE_SOURCE_ID, key=f"{producer}:{kn_id}")


def field_record(source: SourceKey, field_id: str) -> SourceKey:
    """One tracked record per field, owned through the object's source record.

    Each field carries its own fetch time. Tracking fields as versions of one record would make
    every earlier field history once a later delta arrived, whatever order packages came in.
    """
    return SourceKey(source=source.source, key=f"{source.key}#{field_id}")


def stating_record(record: SourceKey, field_id: str) -> SourceKey:
    """The source record that stated a field: the inverse of `field_record`.

    Only a package keeps a tracked record per field. A record of another source is its own.
    """
    suffix = f"#{field_id}"
    if record.source != PACKAGE_SOURCE_ID or not record.key.endswith(suffix):
        return record
    return SourceKey(source=record.source, key=record.key.removesuffix(suffix))


_WAITING = "#waiting"


def waiting_record(record: SourceKey) -> SourceKey:
    """The record of the empty statements that arrived before any value of a tracked field.

    The field's own record cannot hold them: its version would make an earlier value history.
    """
    return SourceKey(source=record.source, key=f"{record.key}{_WAITING}")


def awaited_record(record: SourceKey) -> SourceKey:
    """The field's own record: the inverse of `waiting_record`, or the record itself."""
    return SourceKey(source=record.source, key=record.key.removesuffix(_WAITING))


def record_source(producer: str, record: dict[str, Any]) -> SourceKey:
    """One source key per object, or per observation of one subject and condition set.

    Condition sets are part of the key, so two price breaks of one offer are two records. A
    later fetch of the same set is a new version of that record. An observation with no
    conditions keeps the key of its class, owner and target.
    """
    if "lifecycle" in record and isinstance(record.get("kn_id"), str):
        return object_source(producer, str(record["kn_id"]))
    conditions = _condition_sets(record)
    fields = {
        "producer": producer,
        "record_class": record.get("class"),
        "owner": owner_id(record),
        "target": record.get("target_kn_id"),
        "conditions_sha256": digest(conditions) if conditions else None,
    }
    return SourceKey(source=PACKAGE_SOURCE_ID, key=derive("pkgrecord", fields).text)


def _condition_sets(record: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for field in record.get("fields", []):
        if not isinstance(field, dict):
            continue
        raw = field.get("conditions")
        if not isinstance(raw, dict) or not raw:
            continue
        text = canonical(raw)
        if text in seen:
            continue
        seen.add(text)
        found.append(dict(raw))
    return found


def owner_id(record: dict[str, Any]) -> str:
    """The package KN ID that owns the record's claims."""
    if "lifecycle" in record and isinstance(record.get("kn_id"), str):
        return str(record["kn_id"])
    for key in ("subject_kn_id", "source_kn_id"):
        if isinstance(record.get(key), str):
            return str(record[key])
    raise InterchangeError([problem(("kn_id",), "reference", "name the record")])


def local_owner(state: State, producer: str, kn_id: str) -> str | None:
    """The object of this instance that a package ID names, also after it was retired here."""
    source = object_source(producer, kn_id)
    return stated_object(state, source, None) or anchor(state, source)


def subject_owner(state: State, producer: str, kn_id: str, *, same: bool) -> str | None:
    """The object that an observation or relation of the package belongs to.

    A package of this instance can name an object that another source brought. No record of a package
    leads to it yet, but its KN ID is one of this instance.
    """
    owner = local_owner(state, producer, kn_id)
    return kn_id if owner is None and same and kn_id in state.objects else owner


def object_fields(contract: InterchangeContract) -> frozenset[str]:
    """The fields whose value is a KN ID."""
    return frozenset(
        item.field_id for item in contract.fields_by_id.values() if item.value_kind == "kn_id"
    )


def named_ids(record: dict[str, Any], names: frozenset[str]) -> list[str]:
    """The KN IDs that the identity attributes of a record hold."""
    attributes = _dicts(record.get("identity_attributes"))
    return [str(item["normalized"]) for item in attributes if item["field_id"] in names]


def identity_observation(
    record: dict[str, Any], source: SourceKey, producer: str, names: frozenset[str]
) -> Observation:
    """Attributes and authoritative identifiers. The clock stays fixed so a repeat resumes.

    `names` are the attributes that hold a KN ID of another producer. The version keeps that ID.
    """
    attributes = tuple(
        Reading(
            field_id=str(item["field_id"]),
            value=str(item["normalized"]),
            named=object_source(producer, str(item["normalized"]))
            if item["field_id"] in names
            else None,
        )
        for item in _dicts(record.get("identity_attributes"))
    )
    authoritative = tuple(
        Key(namespace=str(item["namespace"]), issuer=producer, value=str(item["native_id"]))
        for item in _dicts(record.get("identifiers"))
        if item.get("authority") == "authoritative"
    )
    version = digest(
        {
            "attributes": tuple((item.field_id, item.value) for item in attributes),
            "identifiers": tuple(item.parts for item in authoritative),
        }
    )
    return Observation(
        record=source,
        version=version or "import",
        observed_at=IDENTITY_AT,
        attributes=attributes,
        authoritative=authoritative,
    )


def inactive_ids(
    state: State, records: tuple[dict[str, Any], ...], producer: str, *, same: bool
) -> frozenset[str]:
    """Package ids whose local object is already retired or merged."""
    found: list[str] = []
    for record in records:
        try:
            package_id = owner_id(record)
        except InterchangeError:
            continue
        owner = package_id if same else local_owner(state, producer, package_id)
        item = None if owner is None else state.objects.get(owner)
        if item is not None and item.state != "active":
            found.append(package_id)
    return frozenset(found)


def mint_same(
    locked: LockedJournal,
    records: tuple[dict[str, Any], ...],
    producer: str,
    evidence: str,
    inactive: frozenset[str],
) -> None:
    """Append the package KN ID. A second import finds the object and does not mint again."""
    for record in records:
        if "lifecycle" not in record or not isinstance(record.get("kn_id"), str):
            continue
        kn_id = str(record["kn_id"])
        if kn_id in inactive:
            continue
        _mint_one(locked, kn_id, str(record.get("class")), object_source(producer, kn_id), evidence)


def link_records(
    locked: LockedJournal,
    links: tuple[tuple[SourceKey, str], ...],
    producer: str,
    at: datetime,
    evidence: str,
    *,
    same: bool,
) -> None:
    """Point an observation or relation at its subject.

    One that is linked already stays: a reviewed split can have given it another object than the one
    that the record of its subject has now.
    """
    for source, package_id in links:
        if locked.state.link_owner(source) is not None:
            continue
        owner = subject_owner(locked.state, producer, package_id, same=same)
        if owner is None:
            raise InterchangeError([problem(("subject_kn_id",), "reference", UNKNOWN_OBJECT)])
        if local_owner(locked.state, producer, package_id) is None:
            # A replay finds the object by this link, also when the instance ID has changed.
            _link(locked, object_source(producer, package_id), owner, at, evidence)
        _link(locked, source, owner, at, evidence)


def finish_lifecycle(
    locked: LockedJournal,
    records: tuple[dict[str, Any], ...],
    producer: str,
    at: datetime,
    evidence: str,
    *,
    same: bool,
) -> None:
    """Retire or merge after claims. A package that omits an object does not retire it."""
    when = at if at >= IDENTITY_AT else IDENTITY_AT
    for record in records:
        if "lifecycle" not in record or not isinstance(record.get("kn_id"), str):
            continue
        _finish_one(locked, record, producer, when, evidence, same=same)


def _mint_one(
    locked: LockedJournal, kn_id: str, class_id: str, source: SourceKey, evidence: str
) -> None:
    state = locked.state
    existing = state.objects.get(kn_id)
    if existing is not None:
        if existing.entity_class != class_id:
            raise InterchangeError(
                [problem(("class",), "reference", "keep the class of this kn identifier")]
            )
        return
    anchored = anchor(state, source)
    if anchored is not None:
        return
    _append(
        locked,
        Mint(kn_id=kn_id, entity_class=class_id, anchor=source),
        IDENTITY_AT,
        evidence,
        "Interchange import preserved the kn identifier",
    )


def _link(
    locked: LockedJournal, source: SourceKey, kn_id: str, at: datetime, evidence: str
) -> None:
    _append(
        locked,
        Link(record=source, kn_id=kn_id, method="existing_link"),
        at,
        evidence,
        "Interchange import linked the source record",
    )


def _finish_one(
    locked: LockedJournal,
    record: dict[str, Any],
    producer: str,
    at: datetime,
    evidence: str,
    *,
    same: bool,
) -> None:
    lifecycle = record.get("lifecycle")
    if not isinstance(lifecycle, dict):
        return
    package_id = str(record["kn_id"])
    owner = package_id if same else local_owner(locked.state, producer, package_id)
    if owner is None:
        return
    item = locked.state.objects.get(owner)
    if item is None or item.state != "active":
        return
    state = lifecycle.get("state")
    if state == "retired":
        _append(locked, Retire(kn_id=owner), at, evidence, "Interchange import retired the object")
    elif state == "merged":
        _merge(locked, lifecycle, owner, producer, at, evidence, same=same)


def _merge(
    locked: LockedJournal,
    lifecycle: dict[str, object],
    owner: str,
    producer: str,
    at: datetime,
    evidence: str,
    *,
    same: bool,
) -> None:
    redirects = lifecycle.get("redirects")
    if not isinstance(redirects, list) or not redirects or not isinstance(redirects[0], str):
        return
    survivor = redirects[0] if same else local_owner(locked.state, producer, redirects[0])
    # Both can be one object here, because they share an authoritative identifier.
    if survivor is None or survivor == owner:
        return
    known = locked.state.objects.get(survivor)
    if known is not None and known.state == "retired":
        # The survivor was retired here, so it takes no other object.
        return
    proof = _proof(locked.state, owner, survivor, at)
    if proof is None:
        raise InterchangeError(
            [
                problem(
                    ("lifecycle",), "lifecycle", "a merge needs a shared authoritative identifier"
                )
            ]
        )
    _append(
        locked,
        Merge(kn_id=owner, survivor=survivor, authoritative=proof),
        at,
        evidence,
        "Interchange import merged the object",
    )


def _proof(state: State, left: str, right: str, at: datetime) -> Identifier | None:
    for holding in state.owned(left).values():
        payload = holding.event.payload
        if not isinstance(payload, Identifier) or not _current(payload, at):
            continue
        if _held(state, right, payload, at):
            return payload
    return None


def _held(state: State, kn_id: str, proof: Identifier, at: datetime) -> bool:
    for holding in state.owned(kn_id).values():
        known = holding.event.payload
        if (
            isinstance(known, Identifier)
            and (known.namespace, known.value, known.issuer)
            == (proof.namespace, proof.value, proof.issuer)
            and _current(known, at)
        ):
            return True
    return False


def _current(identifier: Identifier, at: datetime) -> bool:
    return (
        identifier.authority == "authoritative"
        and identifier.valid_from <= at
        and (identifier.valid_to is None or at < identifier.valid_to)
    )


def _append(
    locked: LockedJournal,
    payload: Mint | Link | Retire | Merge,
    at: datetime,
    evidence: str,
    reason: str,
) -> None:
    locked.append(
        event(
            payload,
            previous=locked.head,
            occurred_at=at,
            actor=ACTOR,
            reason=reason,
            evidence=evidence,
        )
    )


def _dicts(value: object) -> tuple[dict[str, object], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, dict))
