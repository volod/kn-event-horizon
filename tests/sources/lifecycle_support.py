"""Stage synthetic reviewed documents and profile evidence for lifecycle tests."""

import shutil
from pathlib import Path

import pytest
import yaml

from kn.contracts.document import read_document
from kn.quality.project_root import ROOT_MARKERS
from kn.sources import seeds
from kn.sources.lifecycle import State

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "space:fixture-snapshot"
PAYLOAD = ROOT / "tests/fixtures/fixture/snapshot.json"
PROFILE = ROOT / "domains/fixture/snapshot.yaml"
EVIDENCE = '<testsuite tests="1"><testcase name="test_fixture_profile"/></testsuite>'
REGISTRY = Path(__file__).parent / "fixtures/lifecycle/space.yaml"
# Checkout directories that commands read from the project root, such as the interchange contract
# that a rebuild replays the exchange ledger with.
PROJECT_DIRECTORIES = ("contracts",)


def stage_registry(root: Path, patch: pytest.MonkeyPatch) -> Path:
    resources = root / "resources"
    shutil.copytree(seeds.RESOURCES, resources)
    for path in resources.glob("*-lifecycle.yaml"):
        path.write_text(
            "format: kn.source-catalogue.lifecycle.v1\nregistrations: []\ndecisions: []\n",
            encoding="ascii",
        )
    (resources / "source-ranks.yaml").write_text("overrides: []\n", encoding="ascii")
    manifest = resources / "space-lifecycle.yaml"
    shutil.copyfile(REGISTRY, manifest)
    patch.setattr(seeds, "RESOURCES", resources)
    patch.setattr(seeds, "discover_project_root", lambda: root)
    return manifest


def stage_project_root(root: Path) -> None:
    """Make `root` a project root: the markers and links to the checkout's reviewed contracts."""
    for marker in ROOT_MARKERS:
        (root / marker).touch()
    for name in PROJECT_DIRECTORIES:
        if not (root / name).exists():
            (root / name).symlink_to(ROOT / name, target_is_directory=True)


def stage_profile(root: Path) -> Path:
    stage_project_root(root)
    shutil.copy(PAYLOAD, root)
    (root / "suite.xml").write_text(EVIDENCE, encoding="ascii")
    return Path(shutil.copy(PROFILE, root))


def append_pause(manifest: Path, state: State = "paused") -> None:
    document = read_document(manifest)
    document["decisions"].append(
        {
            "source_id": SOURCE,
            "state": state,
            "approver": "fixture-approver",
            "reference": "fixture-pause",
            "date": "2026-11-27",
        }
    )
    manifest.write_text(yaml.safe_dump(document), encoding="ascii")
