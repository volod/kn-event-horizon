"""The pinned InvenTree counterpart in deploy/versions.yaml and the checks against a release."""

import re
from pathlib import Path

import pytest

from kn.interchange.inventree import release
from kn.interchange.inventree.release import (
    ReleaseError,
    load_release,
    main,
    pin_differences,
    read_pins,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DESIGN = PROJECT_ROOT / "docs" / "design" / "integrations" / "inventree.md"
# A row of the target release table: | `image` ... | `tag` | `digest` |
TABLE_ROW = re.compile(r"^\| `([a-z/]+)`[^|]*\| `([^`]+)` \| `(sha256:[0-9a-f]{64})` \|$")
RELEASE_LINK = re.compile(r"release tag\s+\[`(v[0-9.]+)`\]")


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


def test_the_design_target_table_agrees_with_the_manifest() -> None:
    text = DESIGN.read_text(encoding="utf-8")
    section = text.split("## Target release", 1)[1].split("\n## ", 1)[0]
    rows = {
        m.group(1): (m.group(2), m.group(3))
        for m in map(TABLE_ROW.match, section.splitlines())
        if m
    }
    pinned = load_release(PROJECT_ROOT)
    names = {
        "inventree/inventree": "INVENTREE",
        "postgres": "POSTGRES",
        "redis": "REDIS",
        "caddy": "CADDY",
    }
    assert {names[image]: pin for image, pin in rows.items()} == pinned.pins
    link = RELEASE_LINK.search(section)
    assert link is not None and link.group(1) == pinned.tag
    assert f"API version {pinned.api_version}" in section or f"API {pinned.api_version}" in section


def test_a_release_with_the_manifest_pins_has_no_differences(tmp_path: Path) -> None:
    pinned = load_release(PROJECT_ROOT)
    path = _versions_env(tmp_path / "versions.env", pinned.pins)
    assert read_pins(path) == pinned.pins
    assert pin_differences(pinned, path) == []
    assert main(["--root", str(PROJECT_ROOT), "check-pins", str(path)]) == 0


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


def test_the_fields_print_for_the_shell(capsys: pytest.CaptureFixture[str]) -> None:
    pinned = load_release(PROJECT_ROOT)
    for field, expected in (
        ("tag", pinned.tag),
        ("repository", pinned.repository),
        ("api", str(pinned.api_version)),
    ):
        assert main(["--root", str(PROJECT_ROOT), field]) == 0
        assert capsys.readouterr().out == expected + "\n"


def test_a_manifest_without_the_section_is_an_error(tmp_path: Path) -> None:
    (tmp_path / release.MANIFEST).parent.mkdir()
    (tmp_path / release.MANIFEST).write_text("images: {}\n", encoding="utf-8")
    with pytest.raises(ReleaseError, match="no valid inventree section"):
        load_release(tmp_path)
    assert main(["--root", str(tmp_path), "tag"]) == 1
