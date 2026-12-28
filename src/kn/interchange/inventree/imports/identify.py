"""Resolve listed objects to KN IDs: ledger binding, source record, natural key, scored match.

A natural key is what makes two records one object by definition: legal manufacturer plus exact
MPN, supplier plus SKU, part plus packaging, or a document's URI. It is registered as an
authoritative identifier of the object, so the recorded match names it. Every decision goes through
the identity resolver and is in its journal. A match that needs a person is recorded once for the
review queue, and the object is left out of the import until then.

A replay asks the same questions again and finds the recorded answers, so it assigns no new KN ID.
"""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.contracts.model import canonical
from kn.engine.loader import ACTOR
from kn.identity import store
from kn.identity.events import Event, event
from kn.identity.journal import Journal, LockedJournal
from kn.identity.matching.ingest import submit
from kn.identity.matching.normalizers import normalize
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.matching.registry import current_attributes, holder, is_active
from kn.identity.matching.resolve import resolve
from kn.identity.model import Identifier, Link, Match, Payload, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State, is_left_out
from kn.interchange.inventree.imports.ledger import LedgerView

REVIEW = "identity_review"
BINDING_CONFLICT = "binding_conflict"
AMBIGUOUS = "identity_ambiguous"
_NATURAL_KEY = "InvenTree import: exact natural key"
_BINDING = "InvenTree import: exchange ledger binding"


@dataclass(frozen=True, slots=True)
class NaturalKey:
    """The attributes that identify an object of a class. `scope` is the KN ID they belong to."""

    namespace: str
    # The field that holds the KN ID of the scope, and the field that tells objects apart in it.
    scope_field: str | None
    scope: str | None
    field_id: str
    # Already normalized by the class's match profile.
    value: str

    @property
    def key(self) -> Key:
        issuer = self.scope or self.namespace
        return Key(
            namespace=self.namespace, issuer=issuer, value=canonical([self.scope, self.value])
        )


@dataclass(frozen=True, slots=True)
class Claimant:
    """One listed object that asks for its KN ID."""

    resource: str
    key: str
    record: SourceKey
    class_id: str
    attributes: Mapping[str, str]
    capture: Metadata
    natural: NaturalKey | None = None


@dataclass(frozen=True, slots=True)
class Resolved:
    """The KN ID, and the observation that the loader resumes."""

    kn_id: str
    class_id: str
    record: SourceKey
    observation: Observation


class Resolver:
    """Resolves the objects of one import in dependency order, inside its load transaction."""

    def __init__(
        self,
        connection: Connection,
        journal: Journal,
        profiles: Mapping[str, Profile],
        ledger: LedgerView,
        before: int | None,
    ) -> None:
        self.connection = connection
        self.journal = journal
        self.profiles = profiles
        self.ledger = ledger
        # The journal position of an earlier load of the same import, for a replay.
        self.before = before

    def state(self) -> State:
        with self.journal.locked() as locked:
            return locked.state

    def owner(self, record: SourceKey) -> str | None:
        """The KN ID behind a source record, as the recorded load saw it.

        A load that resumes after an interruption also finds what was linked since.
        """
        state = self.state()
        return state.link_owner(record, self.before) or state.link_owner(record)

    def resolve(self, claimant: Claimant) -> Resolved | str:
        """The object's KN ID, or the reason why it has none yet."""
        profile = self.profiles[claimant.class_id]
        plain = _observation(claimant)
        keyed = plain
        if claimant.natural is not None:
            keyed = plain.model_copy(update={"authoritative": (claimant.natural.key,)})
        for candidate in (keyed, plain):
            saved = self.state().requests.get(candidate.fingerprint(profile.digest))
            if saved is not None and _decided(saved.payload) and self._holds(claimant, saved):
                return self._submit(claimant, profile, candidate)
        problem = self._adopt_binding(claimant)
        if problem is not None:
            return problem
        if self.owner(claimant.record) is not None:
            return self._submit(claimant, profile, plain)
        if claimant.natural is not None and not self._register(claimant, claimant.natural, profile):
            return AMBIGUOUS
        return self._submit(claimant, profile, keyed)

    def _submit(
        self, claimant: Claimant, profile: Profile, observation: Observation
    ) -> Resolved | str:
        state = self.state()
        saved = state.requests.get(observation.fingerprint(profile.digest))
        if saved is None:
            match = resolve(state, profile, observation)
            if match.decision == "review" and self._waiting(match, observation):
                return REVIEW
        receipt = submit(
            self.connection,
            self.journal,
            profile,
            observation,
            actor=ACTOR,
            evidence=claimant.capture.record_id,
            reconsider=saved is not None
            and _decided(saved.payload)
            and not self._holds(claimant, saved),
        )
        if receipt.match.decision == "review":
            return REVIEW
        if receipt.match.decision == "left_out":
            return f"object_{receipt.match.trace.route}"
        kn_id = self.owner(claimant.record)
        assert kn_id is not None
        return Resolved(kn_id, claimant.class_id, claimant.record, observation)

    def _holds(self, claimant: Claimant, saved: Event) -> bool:
        """Whether a recorded match still gives the record its object, or still leaves it out.

        An import can stop after the match, and its object be retired before the import resumes.
        """
        return is_left_out(saved) or self.owner(claimant.record) is not None

    def _waiting(self, match: Match, observation: Observation) -> bool:
        """The latest review of this record already shows these candidates for these attributes."""
        latest = next(
            (
                item
                for item in reversed(self.state().matches.values())
                if item.record == match.record
            ),
            None,
        )
        if latest is None or latest.review_observation is None:
            return False
        shown = Observation.model_validate_json(latest.review_observation)
        return (shown.attributes, shown.authoritative) == (
            observation.attributes,
            observation.authoritative,
        ) and _candidates(latest) == _candidates(match)

    def _adopt_binding(self, claimant: Claimant) -> str | None:
        """Link the record of an object that the ledger binds, such as one that KN created."""
        binding = self.ledger.active.get((claimant.resource, claimant.key))
        if binding is None:
            return None
        state = self.state()
        owners = state.resolve(binding.kn_id) if binding.kn_id in state.objects else ()
        linked = self.owner(claimant.record)
        if linked is not None:
            return None if linked in owners else BINDING_CONFLICT
        if len(owners) != 1 or not is_active(state, claimant.class_id, owners[0]):
            return BINDING_CONFLICT
        link = Link(record=claimant.record, kn_id=owners[0], method="existing_link")
        self._append(link, claimant, _BINDING)
        return None

    def _register(self, claimant: Claimant, natural: NaturalKey, profile: Profile) -> bool:
        """Give the object that has this natural key its identifier. False when two have it."""
        state = self.state()
        at = claimant.capture.fetched_at
        current, reserved = holder(state, natural.key, at)
        if current is not None or reserved:
            return True
        owners = {
            owner
            for kn_id in _matching(state, natural, profile, claimant)
            for owner in state.resolve(kn_id)
        }
        if not owners:
            return True
        if len(owners) > 1:
            return False
        key = natural.key
        identifier = Identifier(
            kn_id=owners.pop(),
            namespace=key.namespace,
            issuer=key.issuer,
            value=key.value,
            authority="authoritative",
            valid_from=at,
        )
        self._append(identifier, claimant, _NATURAL_KEY)
        return True

    def _append(self, payload: Payload, claimant: Claimant, reason: str) -> None:
        def write(locked: LockedJournal) -> None:
            locked.append(
                event(
                    payload,
                    previous=locked.head,
                    occurred_at=claimant.capture.fetched_at,
                    actor=ACTOR,
                    reason=reason,
                    evidence=claimant.capture.record_id,
                )
            )

        store.apply(self.connection, self.journal, write)


def _observation(claimant: Claimant) -> Observation:
    capture = claimant.capture
    return Observation(
        record=claimant.record,
        version=capture.fetch_id,
        observed_at=capture.fetched_at,
        attributes=tuple(
            Reading(field_id=name, value=value)
            for name, value in sorted(claimant.attributes.items())
        ),
    )


def _decided(payload: object) -> bool:
    return isinstance(payload, Match) and payload.decision != "review"


def _candidates(match: Match) -> tuple[str, ...]:
    return tuple(item.kn_id for item in match.candidates)


def _matching(
    state: State, natural: NaturalKey, profile: Profile, claimant: Claimant
) -> Iterator[str]:
    """The active objects whose current readings have this natural key."""
    normalizers = {item.field_id: item.normalizer for item in profile.attributes}
    readings = state.attributes.lookup(
        natural.field_id, normalizers[natural.field_id], natural.value
    )
    owners = {state.holdings[key].kn_id for key in readings}
    active = {key for key in owners if is_active(state, claimant.class_id, key)}
    views = current_attributes(state, active, claimant.capture.fetched_at)
    for kn_id, found in views.items():
        if any(_agrees(state, natural, view, normalizers.__getitem__) for view in found):
            yield kn_id


def _agrees(
    state: State, natural: NaturalKey, view: Mapping[str, str], normalizer: Callable[[str], str]
) -> bool:
    stated = view.get(natural.field_id)
    if stated is None or normalize(normalizer(natural.field_id), stated) != natural.value:
        return False
    if natural.scope_field is None:
        return True
    scope = view.get(natural.scope_field)
    return scope in state.objects and natural.scope in state.resolve(str(scope))
