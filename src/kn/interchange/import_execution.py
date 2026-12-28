"""Run the same package steps on a private journal and on the durable ingestion writer."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy.engine import Connection

from kn.engine.identities import Request
from kn.engine.identity_reviews import OpenReview, ReviewNeeded
from kn.engine.loader import load_records, preview_records
from kn.engine.outcomes import RunFailure
from kn.engine.profile import deployed_contracts
from kn.engine.references import MissingRecordedObject, UnknownObject
from kn.identity import store
from kn.identity.issuers import IdentifierKey
from kn.identity.journal import Journal, JournalDraft
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import UnlinkedRecord
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.field_values import fetched_at
from kn.interchange.import_identity import link_records, mint_same
from kn.interchange.import_load import Groups, Planned
from kn.interchange.import_merges import finish_lifecycle
from kn.interchange.import_model import OpenedPackage
from kn.interchange.import_references import unknown_object
from kn.interchange.import_waiting import due
from kn.interchange.model import InterchangeContract

REVIEW = "the package identity needs review"
OFFERED = f"{REVIEW}: decide its items in kn review list and import it again"


class RecordedReferenceError(InterchangeError):
    """A recorded field failed to replay. Skipping it would lose accepted claims."""


class IdentityReviewError(InterchangeError):
    """The package waits for a person. `reviews` holds the matches that need a decision."""

    def __init__(self, reviews: Sequence[OpenReview], *, offered: bool = False) -> None:
        super().__init__([problem((), "identity", OFFERED if offered else REVIEW)])
        self.reviews = tuple(reviews)


@dataclass
class Preview:
    draft: JournalDraft

    def state(self) -> State:
        return self.draft.state

    def write(self, operation: Callable[[JournalDraft], None]) -> None:
        operation(self.draft)

    def load(self, groups: Groups, identities: Sequence[Request] = ()) -> None:
        if groups or identities:
            preview_records(self.draft, groups, identities)


@dataclass
class Writer:
    connection: Connection
    journal: Journal
    deferred: list[int] | None

    def state(self) -> State:
        return self.journal.state()

    def write(self, operation: Callable[[JournalDraft], None]) -> None:
        store.apply(self.connection, self.journal, operation)

    def load(self, groups: Groups, identities: Sequence[Request] = ()) -> None:
        if not groups and not identities:
            return
        loaded = load_records(
            self.connection,
            self.journal,
            groups,
            deployed_contracts(),
            identities=identities,
            defer=self.deferred is not None,
        )
        if self.deferred is not None:
            self.deferred.append(loaded.deferred)


@dataclass(frozen=True)
class PackageLoad:
    opened: OpenedPackage
    contract: InterchangeContract
    profiles: dict[str, Profile]
    planned: Planned
    producer: str
    same: bool
    record_id: str
    inactive: frozenset[str]
    issuers: Mapping[IdentifierKey, str]

    def run(self, target: Preview | Writer) -> None:
        """Preserve event order, including links before observations and lifecycle after claims."""
        try:
            self._apply(target)
        except ReviewNeeded as refusal:
            raise IdentityReviewError(refusal.reviews) from None
        except (RunFailure, UnlinkedRecord):
            raise IdentityReviewError(()) from None
        except MissingRecordedObject:
            raise RecordedReferenceError([unknown_object()]) from None
        except UnknownObject:
            raise InterchangeError([unknown_object()]) from None

    def _apply(self, target: Preview | Writer) -> None:
        at = fetched_at(str(self.opened.manifest["as_of"]))
        records = self.opened.records
        producer, same, evidence = self.producer, self.same, self.record_id
        if same:
            target.write(
                lambda journal: mint_same(journal, records, producer, at, evidence, self.inactive)
            )
        identities = [(*item, evidence) for item in self.planned.identities]
        target.load(self.planned.objects, identities)
        if self.planned.links:
            target.write(
                lambda journal: link_records(
                    journal, self.planned.links, producer, at, evidence, same=same
                )
            )
        target.load(self.planned.others)
        waiting = due(
            target.state(),
            self.planned,
            self.contract,
            self.profiles,
            package_producer=producer,
            same=same,
            incoming_id=evidence,
            incoming=self.opened,
        )
        target.load(waiting)
        target.write(
            lambda journal: finish_lifecycle(
                journal, self.opened, producer, at, evidence, self.issuers, same=same
            )
        )
