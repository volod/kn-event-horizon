"""Decide, without a write, whether loading an import again would record anything new.

An import whose lists did not change can still have news: a decided review or another identity
change settles an object that the last import left out, and the metadata of an object that had its
turn can differ. The import is matched and mapped as a load does it. It says nothing new when each
record states what it stated last and the same objects still wait for the same reasons.
"""

from collections.abc import Iterable

from kn.engine.mapping.model import MappedRecord
from kn.identity.matching.observe import Observation
from kn.identity.matching.resolve import resolve
from kn.identity.model import Payload
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.slots import baseline
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.identify import REVIEW, Claimant, Resolved, Resolver
from kn.interchange.inventree.imports.report import ImportReport, Previous


class NewDecision(Exception):
    """A load would append this identity decision."""


class ReadOnlyResolver(Resolver):
    """Gives the answers of a load, and stops where a load would write a new one."""

    def _append(self, payload: Payload, claimant: Claimant, reason: str) -> None:
        raise NewDecision

    def _submit(
        self, claimant: Claimant, profile: Profile, observation: Observation
    ) -> Resolved | str:
        match = resolve(self.state(), profile, observation)
        if match.decision == "review":
            if self._waiting(match, observation):
                return REVIEW
            raise NewDecision
        if match.decision == "left_out":
            return f"object_{match.trace.route}"
        kn_id = self.owner(claimant.record)
        if kn_id is None:
            raise NewDecision
        return Resolved(kn_id, claimant.class_id, claimant.record, observation)


def repeats(
    collected: Collected,
    records: Iterable[MappedRecord],
    report: ImportReport,
    state: State,
    previous: Previous,
    again: frozenset[str],
) -> bool:
    """Whether the mapped import states only what the last loaded one left behind.

    The records of `again` need a new capture, although their content did not change.
    """
    waited = {item for item in previous.waiting if item[1] in collected.items.get(item[0], {})}
    return waited == report.waiting and all(
        item.delivery.record.key not in again and _known(state, item) for item in records
    )


def _known(state: State, item: MappedRecord) -> bool:
    delivery = item.delivery
    timeline = baseline(state, delivery.record).timeline
    return bool(timeline) and timeline[-1].version.content_digest == delivery.content_digest
