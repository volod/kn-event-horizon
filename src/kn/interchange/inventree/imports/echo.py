"""Tell a value that KN wrote from a value that the owner entered.

A field that reads back as KN's last write is not evidence: KN is its source. A write whose apply
stopped may have landed or not, so both its value and the one before are KN's. One case remains a
statement: the owner changed the field after that write and then set it back. The record's own
later claim shows it, and leaving the field out would keep the owner's withdrawn value.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.identity.tracking.slots import Fields, baseline
from kn.interchange.inventree.imports.wire import Wire
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.echo import echoes
from kn.interchange.sync.sent import Sent, SentValues


@dataclass(frozen=True, slots=True)
class Echoes:
    """KN's last writes as of one import, by resource, counterpart key and field ID."""

    writes: SentValues
    contract: InterchangeContract
    state: State
    # The journal position of an earlier load of the same import, for a replay.
    before: int | None = None

    def history(self, record: SourceKey, before: int | None) -> Fields:
        return baseline(self.state, record, before)

    def is_echo(
        self,
        resource: str,
        key: str,
        field_id: str,
        value: Wire,
        scale: int | None,
        history: Fields,
        claimed_as: str | None = None,
    ) -> bool:
        """`claimed_as` is the field of the claims, when it is not the one that KN wrote."""
        return any(
            not self._claimed_after(history, claimed_as or field_id, sent.recorded_at)
            for sent in self._written(resource, key, field_id, value, scale)
        )

    def is_written(
        self, resource: str, key: str, field_id: str, value: Wire, scale: int | None
    ) -> bool:
        """Whether a value reads as a last write of KN, whatever the owner stated since."""
        return any(True for _ in self._written(resource, key, field_id, value, scale))

    def is_left(self, resource: str, key: str, field_id: str) -> bool:
        """Whether KN surely left a value there. An unconfirmed first write can have failed."""
        sent = self.writes.get((resource, key, field_id), ())
        return bool(sent) and all(entry.value is not None for entry in sent)

    def _written(
        self, resource: str, key: str, field_id: str, value: Wire, scale: int | None
    ) -> Iterator[Sent]:
        for sent in self.writes.get((resource, key, field_id), ()):
            # An empty field is a statement: the owner can clear one.
            if sent.value is not None and self._reads_as(sent.value, field_id, value, scale):
                yield sent

    def _reads_as(self, written: object, field_id: str, value: Wire, scale: int | None) -> bool:
        spec = self.contract.fields_by_id[field_id]
        # A set field, such as the roles of a company, is written as one list.
        candidates = written if isinstance(written, list) else [written]
        return any(
            echoes(item, value, value_kind=spec.value_kind, unit=spec.unit, scale=scale)
            or self._same_object(item, value, spec.value_kind)
            for item in candidates
        )

    def _claimed_after(self, history: Fields, field_id: str, written_at: datetime) -> bool:
        return any(
            self.state.versions[claim.version_id].observed_at > written_at
            for claim in history.latest(field_id).values()
        )

    def _same_object(self, written: object, value: Wire, kind: str) -> bool:
        """KN wrote a KN ID that a merge before this import redirected."""
        if kind != "kn_id" or not isinstance(written, str) or written not in self.state.objects:
            return False
        return value in self.state.resolve(written, self.before)
