"""The stored schema snapshots, their digests, and the profile that limits a comparison."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import SchemaSnapshot, load_snapshot
from kn.interchange.evolution.model import ExternalReport
from kn.interchange.inventree.profiles import InventreeProfile, load_profiles
from kn.review.model import digest

SCHEMAS = Path("interchange") / "inventree" / "schemas"
SNAPSHOT_NAME = "snapshot.json"
MATCHED = "matched"
COMPATIBLE = "compatible"
DRIFTED = "schema_drift"


@dataclass(frozen=True)
class Comparison:
    """How a captured schema relates to the reviewed profiles."""

    # The profile of this schema, or of the nearest reviewed snapshot.
    nearest: InventreeProfile
    # The mapped changes since that snapshot. None when the profile covers this schema.
    report: ExternalReport | None

    @property
    def profile(self) -> InventreeProfile | None:
        """The profile that covers exactly this API version and digest, when there is one."""
        return self.nearest if self.report is None else None

    @property
    def status(self) -> str:
        """What `kn.interchange.inventree.policy` decides on."""
        if self.report is None:
            return MATCHED
        return COMPATIBLE if self.report.classification == COMPATIBLE else DRIFTED


def document(snapshot: SchemaSnapshot) -> dict[str, Any]:
    """The stored form: defaults and IDs that repeat the wire name are left out."""
    stored = snapshot.model_dump(mode="json", exclude_defaults=True)
    for resource in stored.get("resources", ()):
        for operation in resource.get("operations", ()):
            for item in (*operation.get("fields", ()), *operation.get("filters", ())):
                if item["id"] == item["name"]:
                    del item["id"]
    return stored


def sealed(snapshot: SchemaSnapshot) -> SchemaSnapshot:
    """The snapshot with the digest of its API version and facts."""
    return snapshot.model_copy(update={"digest": _digest(snapshot)})


def _digest(snapshot: SchemaSnapshot) -> str:
    return digest(document(snapshot.model_copy(update={"digest": ""})))


def read_sealed(path: Path) -> SchemaSnapshot:
    """A stored snapshot whose digest still describes its facts."""
    snapshot = load_snapshot(path)
    if snapshot.digest != _digest(snapshot):
        raise ContractError(("digest",), "digest", "capture the snapshot again; it was edited")
    return snapshot


def snapshot_path(api_version: str) -> Path:
    """Where the snapshot of an API version is, below the project root."""
    if not api_version.isdecimal():
        raise ContractError(("api_version",), "version", "use a numeric API version")
    return SCHEMAS / api_version / SNAPSHOT_NAME


def load_stored(root: Path, api_version: str) -> SchemaSnapshot | None:
    """The stored snapshot of an API version, when there is one."""
    path = root / snapshot_path(api_version)
    if not path.is_file():
        return None
    snapshot = read_sealed(path)
    if snapshot.api_version != api_version:
        raise ContractError(("api_version",), "version", "store a snapshot under its API version")
    return snapshot


def write_snapshot(path: Path, snapshot: SchemaSnapshot) -> None:
    """Write the stored form; an interrupted write leaves no snapshot under this name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    text = json.dumps(document(snapshot), ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    partial.write_text(text, encoding="ascii")
    partial.replace(path)


def compare(root: Path, captured: SchemaSnapshot, target_api: str) -> Comparison | None:
    """Find the profile of a capture, or compare it with the nearest reviewed snapshot.

    A snapshot is reviewed when a profile covers it. The snapshot of the same API version is
    nearer than the snapshot of the target release. None means that nothing is reviewed.
    """
    profiles = load_profiles(root)
    if covering := _covering(profiles, captured):
        return Comparison(covering, None)
    for api_version in (captured.api_version, target_api):
        snapshot = load_stored(root, api_version)
        if snapshot is not None and (profile := _covering(profiles, snapshot)):
            return Comparison(profile, diff_schemas(snapshot, captured, profile))
    return None


def _covering(
    profiles: tuple[InventreeProfile, ...], snapshot: SchemaSnapshot
) -> InventreeProfile | None:
    return next((profile for profile in profiles if profile.covers(snapshot)), None)


def mapped(root: Path, snapshot: SchemaSnapshot) -> InventreeProfile:
    """The profile that names the mapped subset of a stored snapshot."""
    profile = _covering(load_profiles(root), snapshot)
    if profile is None:
        raise ContractError((), "profile", "name the adapter profile of the earlier snapshot")
    return profile
