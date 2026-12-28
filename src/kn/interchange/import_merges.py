"""A package supplies both observations of a merge key. The registry holds just one."""

from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from kn.identity.issuers import PUBLIC_ISSUERS, IdentifierKey
from kn.identity.journal import JournalDraft
from kn.identity.model import Identifier, Merge, Retire
from kn.identity.state import Holding, State
from kn.identity.transitions import authoritative_holder
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.field_values import fetched_at
from kn.interchange.import_identity import append_identity, local_owner
from kn.interchange.import_issuers import later_objects
from kn.interchange.import_model import IDENTITY_AT, OpenedPackage, PackageMerge
from kn.interchange.package_records import object_source


def for_matching(
    opened: OpenedPackage,
    state: State,
    producer: str,
    issuers: Mapping[IdentifierKey, str],
    *,
    same: bool,
) -> OpenedPackage:
    """Keep shared keys on their registered side, defaulting to the survivor for a new key.

    Two foreign records that do not yet have distinct owners can still match one object by
    the key. Use original link and identifier owners so that replay after transfer makes the
    same identity requests.
    """
    if not opened.merges:
        return opened
    at = max(IDENTITY_AT, fetched_at(str(opened.manifest["as_of"])))
    omit: dict[str, set[IdentifierKey]] = defaultdict(set)
    for source, merge in opened.merges.items():
        left = _original(state, producer, source, same=same)
        right = _original(state, producer, merge.survivor, same=same)
        if left is None and right is None:
            _refuse_other_holder(opened, state, producer, issuers, source, at)
        if left is None or right is None or left == right:
            continue
        for key in merge.shared:
            held = authoritative_holder(state, *key, issuers.get(key, producer), at)
            on_left = held is not None and _held_by(state, held, left)
            omit[merge.survivor if on_left else source].add(key)
    records = tuple(_filtered(item, omit) for item in opened.records)
    return replace(opened, records=records)


def _held_by(state: State, held: Holding, kn_id: str) -> bool:
    """Whether the key was recorded for this object, or an earlier merge moved it there.

    The recorded holder and what it became stay the same after this merge, so a replay decides alike.
    """
    recorded = held.event.payload
    return isinstance(recorded, Identifier) and (
        recorded.kn_id == kn_id or kn_id in later_objects(state, recorded.kn_id)
    )


def _refuse_other_holder(
    opened: OpenedPackage,
    state: State,
    producer: str,
    issuers: Mapping[IdentifierKey, str],
    source: str,
    at: datetime,
) -> None:
    """Refuse a merge of two new objects by a private value that a third object holds here.

    The contract does not carry the issuer. The producer can have stated the value for an object of
    another issuer before it knew this one, and matching by it would join all three. The holder is no
    third object when the package merges it into the same survivor.
    """
    final = _final(opened.merges, source)
    group = {final, *(key for key in opened.merges if _final(opened.merges, key) == final)}
    members = {local_owner(state, producer, key) for key in group}
    for key in opened.merges[source].shared:
        if key[0] in PUBLIC_ISSUERS:
            continue
        held = authoritative_holder(state, *key, issuers.get(key, producer), at)
        if held is not None and held.kn_id not in members:
            hint = "another object here holds the private identifier that proves this merge"
            raise InterchangeError([problem(("lifecycle",), "lifecycle", hint)])


def _final(merges: Mapping[str, PackageMerge], key: str) -> str:
    """The last survivor. A package with a redirect cycle was refused before."""
    while key in merges:
        key = merges[key].survivor
    return key


def _original(state: State, producer: str, key: str, *, same: bool) -> str | None:
    if same:
        return key
    links = state.links(object_source(producer, key))
    return links[0].owner_before(0) if links else None


def _filtered(record: dict[str, Any], omit: dict[str, set[IdentifierKey]]) -> dict[str, Any]:
    skipped = omit.get(str(record.get("kn_id")))
    if not skipped:
        return record
    return record | {
        "identifiers": [
            item
            for item in record["identifiers"]
            if (item["namespace"], item["native_id"]) not in skipped
        ]
    }


def finish_lifecycle(
    locked: JournalDraft,
    opened: OpenedPackage,
    producer: str,
    at: datetime,
    evidence: str,
    issuers: Mapping[IdentifierKey, str],
    *,
    same: bool,
) -> None:
    """Apply redirects after the claims and before any survivor is retired."""
    batch = _Lifecycle(locked, producer, max(at, IDENTITY_AT), evidence, same, issuers)
    batch.redirect(opened.merges)
    for record in opened.records:
        if record.get("lifecycle", {}).get("state") == "retired":
            batch.retire(record["kn_id"])


@dataclass(frozen=True)
class _Lifecycle:
    locked: JournalDraft
    producer: str
    when: datetime
    evidence: str
    same: bool
    issuers: Mapping[IdentifierKey, str]

    def active(self, key: str, *, follow: bool = False) -> str | None:
        state = self.locked.state
        owner = key if self.same else local_owner(state, self.producer, key)
        item = state.objects.get(owner) if owner else None
        if follow and item and item.state == "merged":
            targets = state.resolve(item.kn_id)
            owner = targets[0] if len(targets) == 1 else None
            item = state.objects.get(owner) if owner else None
        return owner if item and item.state == "active" else None

    def retire(self, key: str) -> None:
        if owner := self.active(key):
            append_identity(
                self.locked,
                Retire(kn_id=owner),
                self.when,
                self.evidence,
                "Interchange import retired the object",
            )

    def redirect(self, merges: dict[str, PackageMerge]) -> None:
        pending = deque(merges)
        waiting: dict[str, list[str]] = defaultdict(list)
        while pending:
            source = pending.popleft()
            merge = merges[source]
            owner = self.active(source)
            survivor = self.active(merge.survivor, follow=True)
            if not owner or not survivor or owner == survivor:
                continue
            proof = self.proof(merge, owner, survivor)
            if isinstance(proof, str):
                # Another redirect must transfer the key before it can prove this one.
                waiting[proof].append(source)
                continue
            payload = Merge(kn_id=owner, survivor=survivor, authoritative=proof)
            append_identity(
                self.locked,
                payload,
                self.when,
                self.evidence,
                "Interchange import merged the object",
            )
            pending.extend(waiting.pop(owner, ()))
        if waiting:
            raise _missing_proof()

    def proof(self, merge: PackageMerge, owner: str, survivor: str) -> Identifier | str:
        """The opposite observation, or the current holder that must merge first."""
        other = None
        for key in merge.shared:
            issuer = self.issuers.get(key, self.producer)
            held = authoritative_holder(self.locked.state, *key, issuer, self.when)
            if held is not None and held.kn_id in (owner, survivor):
                return Identifier(
                    kn_id=owner if held.kn_id == survivor else survivor,
                    namespace=key[0],
                    value=key[1],
                    issuer=issuer,
                    authority="authoritative",
                    valid_from=self.when,
                )
            if held is not None:
                other = held.kn_id
        if other is not None:
            return other
        raise _missing_proof()


def _missing_proof() -> InterchangeError:
    hint = "a merge needs a shared authoritative identifier"
    return InterchangeError([problem(("lifecycle",), "lifecycle", hint)])
