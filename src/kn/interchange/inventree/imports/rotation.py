"""Read the metadata of bound objects in turns, because a list answer does not return it.

Each run reads the next objects in a fixed order and starts again after the last one. An edit is
therefore read after at most `objects / read` runs, rounded up. The position is a file under
DATA_DIR. Without it the turn starts again, which reads objects earlier or as late as a full turn.
"""

import json
import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from kn.interchange.inventree.imports.pages import ObjectKey
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.sync.model import EXCHANGE

POSITION_NAME = "metadata-position.json"
# Metadata gets at most one tenth of the request budget: lists stay the main path.
BUDGET_SHARE = 10
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Rotation:
    """Where this run continues, and how much it may read."""

    after: ObjectKey | None
    limit: int
    # The requests that the budget still allows. The lists and lookups come first.
    remaining: Callable[[], int]

    def due(self, adapter: InventreeProfile, bound: Iterable[ObjectKey]) -> Iterator[ObjectKey]:
        """The objects of this run. One is always read, so a turn always ends."""
        order = {item.resource: at for at, item in enumerate(adapter.resources)}

        def place(key: ObjectKey) -> tuple[int, int]:
            return order[key[0]], int(key[1])

        keys = sorted(bound, key=place)
        if self.after is not None and self.after[0] in order:
            start = place(self.after)
            keys = [key for key in keys if place(key) > start] + [
                key for key in keys if place(key) <= start
            ]
        for number, key in enumerate(keys[: self.limit]):
            if number and self.remaining() < 1:
                return
            yield key


@dataclass(frozen=True, slots=True)
class Turn:
    """How much of the turn one run read."""

    objects: int
    read: int

    def summary(self) -> dict[str, int]:
        runs = -(-self.objects // self.read) if self.read else 0
        return {"objects": self.objects, "read": self.read, "runs": runs}


def share(max_requests: int) -> int:
    return max(1, max_requests // BUDGET_SHARE)


def last_read(data_dir: Path, instance_id: str) -> ObjectKey | None:
    """The object after which the next run continues."""
    try:
        resource, key = json.loads(_path(data_dir, instance_id).read_text(encoding="ascii"))
        return str(resource), str(int(key))
    except FileNotFoundError:
        return None
    except (ValueError, TypeError):
        _LOG.warning(
            "the metadata position of %s is unreadable; its turn starts again", instance_id
        )
        return None


def keep_position(data_dir: Path, instance_id: str, last: ObjectKey) -> None:
    """Called after a run that ended, so a failed run leaves its objects for the next one."""
    path = _path(data_dir, instance_id)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(last) + "\n", encoding="ascii")
    partial.chmod(0o600)
    partial.replace(path)


def _path(data_dir: Path, instance_id: str) -> Path:
    return data_dir / EXCHANGE / instance_id / POSITION_NAME
