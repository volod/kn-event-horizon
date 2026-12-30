"""What one import did, for the operator. It names objects by key and never repeats a value."""

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.ledger import Changes
from kn.interchange.sync.model import EXCHANGE

REPORT_NAME = "report.json"
# Reasons an object is left out that need no action: the profile or the boundary decides.
INFORMATIONAL = frozenset(
    {
        "customer_only",
        "internal_part_only",
        "several_manufacturer_parts",
        "subject_not_exchanged",
        "uploaded_file",
    }
)


# Reasons that end only with an edit of the object itself, which an update cursor shows.
SETTLED_BY_EDIT = frozenset({"mpn_missing", "sku_missing", "time_unclear", "value_invalid"})

# What waits for a person or another object: resource, key, field or nothing, and the reason.
type Waiting = tuple[str, str, str, str]


@dataclass(frozen=True, slots=True)
class Skipped:
    """An object that gave no claim, and why."""

    resource: str
    key: str
    reason: str


@dataclass(frozen=True, slots=True)
class Unread:
    """A stated field that gave no claim, and why."""

    resource: str
    key: str
    field: str
    reason: str


@dataclass(slots=True)
class ImportReport:
    loaded: Counter[str] = field(default_factory=Counter)
    echoes: Counter[str] = field(default_factory=Counter)
    skipped: list[Skipped] = field(default_factory=list)
    unread: list[Unread] = field(default_factory=list)
    # The same for fields in the metadata, which each import reads only for some objects.
    unread_metadata: list[Unread] = field(default_factory=list)

    def skip(self, resource: str, key: str, reason: str) -> None:
        self.skipped.append(Skipped(resource, key, reason))

    def ignore(self, resource: str, key: str, name: str, reason: str) -> None:
        self.unread.append(Unread(resource, key, name, reason))

    @property
    def open(self) -> list[Skipped]:
        """The objects that an operator or a later run has to settle."""
        return [item for item in self.skipped if item.reason not in INFORMATIONAL]

    @property
    def incomplete(self) -> bool:
        return bool(self.open or self.unread or self.unread_metadata)

    @property
    def waiting(self) -> frozenset[Waiting]:
        """What a later import can load although the instance did not change."""
        skipped = ((item.resource, item.key, "", item.reason) for item in self.open)
        unread = ((item.resource, item.key, item.field, item.reason) for item in self.unread)
        return frozenset((*skipped, *unread))

    def summary(self, changes: Changes) -> dict[str, object]:
        return {
            "bound": len(changes.bound),
            "counterpart_missing": [
                f"{row.resource}:{row.counterpart_key}" for row in changes.missing
            ],
            "duplicates": [":".join(key) for key in changes.duplicates],
            "echoes": sum(self.echoes.values()),
            "loaded": dict(sorted(self.loaded.items())),
            "skipped": dict(sorted(Counter(item.reason for item in self.skipped).items())),
            "unread_fields": dict(
                sorted(
                    Counter(item.reason for item in (*self.unread, *self.unread_metadata)).items()
                )
            ),
            # Named here: a repeated run writes no report, and the last one read other objects.
            "unread_metadata": [
                f"{item.resource}:{item.key} {item.field}" for item in self.unread_metadata
            ],
        }


def report_path(data_dir: Path, instance_id: str, run_id: str) -> Path:
    return data_dir / EXCHANGE / instance_id / run_id / REPORT_NAME


@dataclass(frozen=True, slots=True)
class Previous:
    """What the report of the last loaded import says to the next one."""

    # The objects that an operator or a later run has to settle.
    open: int
    waiting: frozenset[Waiting]
    # The digests of the records that an update cursor lists only after a change.
    records: Mapping[str, Mapping[str, str]]
    # Second objects of one KN object. They stay open in the ledger until a person merges them.
    duplicates: tuple[str, ...]

    @property
    def unsettled(self) -> frozenset[str]:
        """Resources with an object that can load without an edit, so no cursor may pass it."""
        return frozenset(item[0] for item in self.waiting if item[3] not in SETTLED_BY_EDIT)


def read_previous(path: Path) -> Previous | None:
    """None when the report is gone. The next import then loads again and writes one."""
    try:
        document = json.loads(path.read_text(encoding="ascii"))
        report = ImportReport(
            skipped=[Skipped(**item) for item in document["skipped_objects"]],
            unread=[Unread(**item) for item in document["unread_values"]],
        )
        return Previous(
            len(report.open),
            report.waiting,
            document["records"],
            tuple(document["duplicates"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_report(
    path: Path,
    collected: Collected,
    allowed: Iterable[str],
    report: ImportReport,
    changes: Changes,
    records: Mapping[str, Mapping[str, str]],
) -> None:
    """The full report. Its presence also says that the import reached its end."""
    document = {
        **report.summary(changes),
        "server": collected.server,
        "adapter_profile": collected.adapter.profile_id,
        "fetched_at": collected.fetched_at.isoformat(),
        "listed": {name: len(items) for name, items in sorted(collected.items.items())},
        "complete": sorted(collected.complete),
        "echoes_by_resource": dict(sorted(report.echoes.items())),
        "skipped_objects": [asdict(item) for item in report.skipped],
        "unread_values": [asdict(item) for item in report.unread],
        "records": records,
        "unmapped_resources": sorted(set(allowed) - collected.items.keys()),
        "unmapped_fields": _unmapped(collected),
    }
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    partial = path.with_suffix(".partial")
    text = json.dumps(document, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    partial.write_text(text, encoding="ascii")
    partial.chmod(0o600)
    partial.replace(path)


def _unmapped(collected: Collected) -> dict[str, dict[str, str]]:
    """Every native field KN did not read, with the reason.

    The adapter profile names the fields it leaves unmapped. A listing also reports any other
    field the instance sent. An empty listing still names the profile fields.
    """
    result: dict[str, dict[str, str]] = {}
    for mapping in collected.adapter.resources:
        items = collected.items.get(mapping.resource, {})
        seen = {name for item in items.values() for name in item.native}
        reasons = {name: entry.reason for entry in mapping.unmapped for name in entry.native}
        read = {mapping.key, *(item.native for item in mapping.mappings), *mapping.semantic}
        if mapping.subject is not None:
            read |= set(mapping.subject.natives)
        result[mapping.resource] = {
            name: reasons.get(name, "Not part of the adapter profile")
            for name in sorted((seen | set(reasons)) - read)
        }
    return result
