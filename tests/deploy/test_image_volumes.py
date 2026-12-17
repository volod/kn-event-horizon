"""The VOLUME paths recorded in deploy/versions.yaml match the pinned images.

Runs only locally: it needs the Docker daemon and the pinned image in the local store (make db-up
pulls it), and skips without them. It only reads image metadata.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MANIFEST: dict[str, Any] = yaml.safe_load((ROOT / "deploy" / "versions.yaml").read_text("utf-8"))
IMAGES: dict[str, dict[str, Any]] = MANIFEST["images"]

pytestmark = pytest.mark.integration


def _declared_volumes(reference: str) -> set[str]:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker is not installed")
    result = subprocess.run(
        [docker, "image", "inspect", "-f", "{{json .Config.Volumes}}", reference],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip(f"{reference} is not in the local image store (make db-up pulls it)")
    return {path.rstrip("/") for path in json.loads(result.stdout) or {}}


@pytest.mark.parametrize("name", sorted(IMAGES))
def test_the_manifest_records_every_volume_of_the_image(name: str) -> None:
    entry = IMAGES[name]
    reference = f"{entry['image']}:{entry['tag']}@{entry['digest']}"
    recorded = {path.rstrip("/") for path in entry["volumes"]}
    assert _declared_volumes(reference) == recorded
