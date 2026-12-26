"""Digest the project files, to tell whether a recorded test pass still covers them."""

import hashlib
import json
import subprocess
from pathlib import Path

Manifest = dict[str, str]
"""Content digests of the project files, by path."""
# Some tests consume templates and data under docs/. Only prose is exempt.
UNRELATED = ("scripts/human/", "docs/impl/full-suite.json")


def prose(path: str) -> bool:
    return path.endswith(".md") and (path.startswith("docs/") or "/" not in path)


class ManifestError(Exception):
    """The project files cannot be read from Git."""


def manifest(root: Path, ignored: tuple[str, ...] = (), *, skip_prose: bool = False) -> Manifest:
    """Digest every tracked and new file of the project except those below `ignored`."""
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ManifestError(result.stderr.strip() or "git ls-files failed")
    paths = {path for path in result.stdout.split("\0") if path and not path.startswith(ignored)}
    return {
        path: hashlib.sha256((root / path).read_bytes()).hexdigest()
        for path in sorted(paths)
        if not (skip_prose and prose(path)) and (root / path).is_file()
    }


def content_digest(contents: Manifest) -> str:
    """One digest for the content of all files in a manifest."""
    return hashlib.sha256(json.dumps(contents, sort_keys=True).encode()).hexdigest()
