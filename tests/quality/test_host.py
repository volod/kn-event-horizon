from pathlib import Path

import pytest

from kn.quality.host import GIB, WEAK_HOST_BYTES, is_weak, total_memory


@pytest.mark.parametrize(
    ("total", "weak"),
    [(15 * GIB, True), (WEAK_HOST_BYTES - 1, True), (WEAK_HOST_BYTES, False), (None, False)],
)
def test_a_computer_below_the_limit_is_weak(total: int | None, weak: bool) -> None:
    assert is_weak(total) is weak


def test_the_total_memory_is_read_or_unknown(tmp_path: Path) -> None:
    path = tmp_path / "meminfo"
    assert total_memory(path) is None
    path.write_text("MemFree: 1 kB\n", encoding="ascii")
    assert total_memory(path) is None
    path.write_text("MemTotal:       16 kB\n", encoding="ascii")
    assert total_memory(path) == 16 * 1024
