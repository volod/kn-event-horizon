"""The test-stack client reaches only loopback HTTPS with a private token file."""

from pathlib import Path

import pytest

from kn.interchange.inventree import seed_command
from kn.interchange.inventree.client import (
    ClientError,
    loopback_url,
    read_token,
)


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://localhost:28080", "https:// only"),
        ("https://inventree.lan:8443", "loopback"),
        ("https://192.168.1.20:8443", "loopback"),
        ("https://localhost.example.com", "loopback"),
    ],
)
def test_any_other_url_is_refused(url: str, message: str) -> None:
    with pytest.raises(ClientError, match=message):
        loopback_url(url)


def test_the_token_comes_from_a_private_file(tmp_path: Path) -> None:
    path = tmp_path / "token"
    path.write_text("inv-abc\nignored\n", encoding="utf-8")
    path.chmod(0o600)
    assert read_token(path) == "inv-abc"
    path.chmod(0o644)
    with pytest.raises(ClientError, match="mode 600"):
        read_token(path)
    path.write_text("", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ClientError, match="empty"):
        read_token(path)


def test_the_seed_command_refuses_a_remote_url_and_a_missing_catalogue(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    common = ["--ca-file", str(tmp_path / "ca"), "--token-file", str(tmp_path / "token")]
    catalogue = Path(__file__).resolve().parents[2] / "fixtures/inventree/seed/catalogue.json"
    remote = ["--url", "https://inventree.lan:8443", "--catalogue", str(catalogue), *common]
    assert seed_command.main(remote) == 1
    assert "only a test stack on this host's loopback" in caplog.text
    missing = [
        "--url",
        "https://localhost:28443",
        "--catalogue",
        str(tmp_path / "none.json"),
        *common,
    ]
    assert seed_command.main(missing) == 1
