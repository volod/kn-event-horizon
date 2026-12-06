"""Preserve the operator's HTTP profile by the digest embedded in each response."""

import json
from pathlib import Path
from typing import Any

from kn.archive.files import check_directories, publish, read_small, staging, synced_write
from kn.archive.model import ArchiveError
from kn.contracts.document import MAX_DOCUMENT_BYTES
from kn.contracts.model import canonical
from kn.review.model import digest
from kn.sources.config.schema import validate_schema
from kn.sources.config.semantics import validate_semantics

_DIRECTORY = "http-profiles"


def retain_profile(root: Path, config: dict[str, Any]) -> None:
    """Publish before capture so a committed response always has its replay profile."""
    config_digest = digest(config)
    destination = _path(root, config_digest)
    if destination.exists() or destination.is_symlink():
        read_profile(root, config_digest)
        return
    content = canonical(config).encode("ascii")
    if len(content) > MAX_DOCUMENT_BYTES:
        raise ArchiveError("http_replay_profile_size")
    with staging(root, _DIRECTORY) as pending:
        file = pending / destination.name
        synced_write(file, content)
        file.chmod(0o600)
        publish(file, destination, root)


def read_profile(root: Path, config_digest: str) -> dict[str, Any]:
    try:
        contents = read_small(_path(root, config_digest), MAX_DOCUMENT_BYTES)
    except ArchiveError as error:
        if error.code == "archive_file_missing":
            raise ArchiveError("http_replay_profile_missing") from None
        raise
    try:
        config = json.loads(contents)
        if not isinstance(config, dict) or digest(config) != config_digest:
            raise ValueError
    except (ValueError, RecursionError):
        raise ArchiveError("http_replay_profile_digest") from None
    validate_schema(config)
    validate_semantics(config, offline_catalogue=False)
    return config


def _path(root: Path, config_digest: str) -> Path:
    directory = root / _DIRECTORY
    check_directories(root, directory)
    return directory / f"{config_digest}.json"
