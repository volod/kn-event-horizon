"""Tell a value that KN wrote from a value that the owner entered.

A field that reads back as KN's last write is not evidence: KN is its source. One case remains a
statement: the owner changed the field after that write and then set it back. The record's own
later claim shows it, and leaving the field out would keep the owner's withdrawn value.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.identity.tracking.fields import Fields, baseline
from kn.interchange.inventree.imports.wire import Wire
from kn.interchange.ledger.model import Receipt
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.echo import echoes


@dataclass(frozen=True, slots=True)
class Echoes:
    """KN's last writes as of one import, by resource, counterpart key and field ID."""

    writes: Mapping[tuple[str, str, str], Receipt]
    contract: InterchangeContract
    state: State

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
    ) -> bool:
        receipt = self.writes.get((resource, key, field_id))
        if receipt is None or receipt.written is None:
            return False
        if self._claimed_after(history, field_id, receipt.recorded_at):
            return False
        spec = self.contract.fields_by_id[field_id]
        written = json.loads(receipt.written.value)
        # A set field, such as the roles of a company, is written as one list.
        candidates = written if isinstance(written, list) else [written]
        return any(
            echoes(item, value, value_kind=spec.value_kind, unit=spec.unit, scale=scale)
            or self._same_object(item, value, spec.value_kind)
            for item in candidates
        )

    def _claimed_after(self, history: Fields, field_id: str, written_at: datetime) -> bool:
        return any(
            self.state.versions[slot.version_id].observed_at > written_at
            for slot in history.slots.get(field_id, {}).values()
        )

    def _same_object(self, written: object, value: Wire, kind: str) -> bool:
        """KN wrote a KN ID that a later merge redirected."""
        if kind != "kn_id" or not isinstance(written, str) or written not in self.state.objects:
            return False
        return value in self.state.resolve(written)
