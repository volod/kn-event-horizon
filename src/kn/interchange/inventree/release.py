"""The pinned InvenTree counterpart release, read from deploy/versions.yaml.

The manifest is the single source for the vl-itree release tag and commit, the target InvenTree
and API versions, and the four image pins. The shell helpers read it through this module's command
line; they never repeat the values.
"""

import argparse
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

MANIFEST = Path("deploy") / "versions.yaml"
SECTION = "inventree"
# A line of vl-itree's docker/versions.env: NAME_TAG=value or NAME_DIGEST=value.
PIN_LINE = re.compile(r"^([A-Z]+)_(TAG|DIGEST)=(\S+)$")
LOG = logging.getLogger(__name__)


class ReleaseError(RuntimeError):
    """The manifest or a release's pin file is missing or inconsistent."""


@dataclass(frozen=True)
class Release:
    """The vl-itree release that pins the InvenTree target, and its image pins."""

    repository: str
    tag: str
    commit: str
    version: str
    api_version: int
    pins: dict[str, tuple[str, str]]

    def pin_lines(self) -> list[str]:
        """The pins as vl-itree's docker/versions.env writes them, sorted."""
        return sorted(
            line
            for name, (tag, digest) in self.pins.items()
            for line in (f"{name}_TAG={tag}", f"{name}_DIGEST={digest}")
        )


def load_release(root: Path) -> Release:
    """Read the InvenTree section of the version manifest under the project root."""
    path = root / MANIFEST
    try:
        section: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))[SECTION]
        vl_itree, target = section["vl_itree"], section["target"]
        pins = {
            name: (str(image["tag"]), str(image["digest"]))
            for name, image in section["images"].items()
        }
        return Release(
            repository=str(vl_itree["repository"]),
            tag=str(vl_itree["release"]),
            commit=str(vl_itree["commit"]),
            version=str(target["version"]),
            api_version=int(target["api_version"]),
            pins=pins,
        )
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        raise ReleaseError(f"{path}: no valid {SECTION} section ({error})") from error


def read_pins(path: Path) -> dict[str, tuple[str, str]]:
    """The image pins of a vl-itree docker/versions.env."""
    values: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := PIN_LINE.match(line.strip()):
            name, kind, value = match.groups()
            values.setdefault(name, {})[kind] = value
    if any(set(value) != {"TAG", "DIGEST"} for value in values.values()):
        raise ReleaseError(f"{path}: every image needs a _TAG and a _DIGEST line")
    return {name: (value["TAG"], value["DIGEST"]) for name, value in values.items()}


def pin_differences(release: Release, versions_env: Path) -> list[str]:
    """Pins where a vl-itree checkout differs from the manifest, as readable lines."""
    actual = read_pins(versions_env)
    return [
        f"{name}: manifest {release.pins.get(name)}, release {actual.get(name)}"
        for name in sorted(set(release.pins) | set(actual))
        if release.pins.get(name) != actual.get(name)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project root")
    parser.add_argument(
        "field", choices=("tag", "commit", "repository", "version", "api", "check-pins")
    )
    parser.add_argument("versions_env", nargs="?", type=Path, help="docker/versions.env to check")
    arguments = parser.parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    try:
        release = load_release(arguments.root)
        if arguments.field == "check-pins":
            if arguments.versions_env is None:
                parser.error("check-pins needs the path of docker/versions.env")
            differences = pin_differences(release, arguments.versions_env)
            for line in differences:
                LOG.error("ERROR: pin differs from %s: %s", MANIFEST, line)
            return 1 if differences else 0
    except ReleaseError as error:
        LOG.error("ERROR: %s", error)
        return 1
    values = {
        "tag": release.tag,
        "commit": release.commit,
        "repository": release.repository,
        "version": release.version,
        "api": str(release.api_version),
    }
    sys.stdout.write(values[arguments.field] + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
