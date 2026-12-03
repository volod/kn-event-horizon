"""Admission and local location resolution for a prefetched package."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.packages.files import PackageError, PackageLimits
from kn.quality.project_root import discover_project_root
from kn.review.model import digest
from kn.sources.config.schema import CrawlerConfigError

BULK_FILE = "bulk_file"


@dataclass(frozen=True, slots=True)
class PackageStream:
    stream: StreamKey
    config_digest: str
    request_budget: int = 0

    @classmethod
    def for_source(cls, source_id: str, config_digest: str) -> "PackageStream":
        return cls(StreamKey(source_id, DEFAULT_SCOPE, LIVE_NAMESPACE), config_digest)


@dataclass(frozen=True, slots=True)
class PackageProfile:
    registration: PackageStream
    entry_point: str
    limits: PackageLimits
    location_env: str
    default_directory: str
    retention_days: int
    expected_files: tuple[str, ...]

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "PackageProfile":
        raw = config["raw"]
        package = config["access"].get("package")
        if (
            config["approval"]["state"] != "enabled"
            or package is None
            or raw["format"] != "blob"
            or config["cursor"]["strategy"] != "snapshot_hash"
        ):
            raise CrawlerConfigError(
                ("access", "package"),
                "unsupportedProfile",
                "use an enabled package source with a snapshot hash cursor and blob format",
            )
        return cls(
            PackageStream.for_source(config["identity"]["source_id"], digest(config)),
            config["parse"]["entry_point"],
            PackageLimits.from_profile(package),
            package["location_env"],
            package["default_directory"],
            raw["retention_days"],
            tuple(item["path"] for item in package["expected_files"]),
        )

    def location(self, data_dir: Path) -> Path:
        configured = os.environ.get(self.location_env)
        root: Path | None = None
        if configured is None:
            root = discover_project_root()
            configured = dotenv_values(root / ".env", interpolate=False).get(self.location_env)
        if not configured:
            return data_dir / self.default_directory
        if configured.startswith("gdrive:"):
            raise PackageError("package_location")
        path = Path(configured)
        return path if path.is_absolute() else (root or discover_project_root()) / path
