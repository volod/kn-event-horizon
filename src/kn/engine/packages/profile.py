"""Admission and local location resolution for a prefetched package."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey
from kn.engine.packages.files import PackageLimits, read_package_files
from kn.engine.packages.layout import PackageLayout
from kn.engine.packages.locations import configured_value, resolve_location
from kn.engine.packages.staging import PackageStaging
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
    layout: PackageLayout
    staged: bool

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
            PackageLayout.model_validate(
                {
                    "expected_files": package["expected_files"],
                    "csv_dialect": package.get("csv_dialect"),
                    "additional_files": package.get(
                        "additional_files", "forbid" if "csv_dialect" in package else "parser"
                    ),
                }
            ),
            package.get("input", "direct") == "staged",
        )

    def files(self, data_dir: Path, archive_root: Path) -> dict[str, bytes]:
        location = self.location(data_dir)
        if self.staged:
            domain, _, source = self.registration.stream.source_id.partition(":")
            return PackageStaging(archive_root, domain, source, self.limits).latest_files(location)
        return read_package_files(location, self.limits)

    def location(self, data_dir: Path) -> Path:
        configured = os.environ.get(self.location_env)
        root: Path | None = None
        if configured is None:
            root = discover_project_root()
            configured = configured_value(self.location_env, root)
        return resolve_location(configured, data_dir / self.default_directory, root)
