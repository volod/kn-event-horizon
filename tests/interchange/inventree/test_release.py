"""The pinned InvenTree counterpart in deploy/versions.yaml and the checks against a release."""

import re
from pathlib import Path

import pytest

from kn.interchange.inventree.release import (
    ReleaseError,
    load_release,
    main,
    pin_differences,
    read_pins,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _versions_env(path: Path, pins: dict[str, tuple[str, str]]) -> Path:
    lines = ["# comment", *(f"{n}_TAG={t}\n{n}_DIGEST={d}" for n, (t, d) in pins.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_the_manifest_pins_the_release_and_the_four_images() -> None:
    pinned = load_release(PROJECT_ROOT)
    assert re.fullmatch(r"v\d+\.\d+\.\d+", pinned.tag)
    assert re.fullmatch(r"[0-9a-f]{40}", pinned.commit)
    assert set(pinned.pins) == {"INVENTREE", "POSTGRES", "REDIS", "CADDY"}
    assert pinned.pins["INVENTREE"][0] == pinned.version
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", digest) for _, digest in pinned.pins.values())


def test_a_changed_or_missing_pin_is_reported(tmp_path: Path) -> None:
    pinned = load_release(PROJECT_ROOT)
    changed = dict(pinned.pins, REDIS=("8.0-alpine", "sha256:" + "0" * 64))
    del changed["CADDY"]
    path = _versions_env(tmp_path / "versions.env", changed)
    assert [line.split(":")[0] for line in pin_differences(pinned, path)] == ["CADDY", "REDIS"]
    assert main(["--root", str(PROJECT_ROOT), "check-pins", str(path)]) == 1


def test_an_image_without_a_digest_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "versions.env"
    path.write_text("REDIS_TAG=7\n", encoding="utf-8")
    with pytest.raises(ReleaseError, match="_TAG and a _DIGEST"):
        read_pins(path)
