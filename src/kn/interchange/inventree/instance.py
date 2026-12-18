"""How this host reaches one InvenTree instance: its reviewed profile and the host's variables.

The profile is tracked and holds no secret. The CA file, its fingerprint and the token file belong
to the host and come from the KN_INVENTREE_* variables (docs/guide/inventree-instance.md).
"""

import hashlib
import os
import ssl
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.interchange.inventree.access import (
    API_PATH,
    INSTANCES,
    AccessError,
    check_access,
    load_config,
)
from kn.review.model import digest

URL_VARIABLE = "KN_INVENTREE_URL"
CA_VARIABLE = "KN_INVENTREE_CA_FILE"
CA_DIGEST_VARIABLE = "KN_INVENTREE_CA_SHA256"
SECRETS = Path("secrets") / "inventree"
CERTIFICATE_END = "-----END CERTIFICATE-----"


@dataclass(frozen=True)
class Instance:
    """One instance and the limits that its profile sets for a request."""

    instance_id: str
    source_id: str
    url: str
    # None: the system's trust store verifies the certificate.
    ca_file: Path | None
    token_file: Path
    timeout_seconds: int
    max_response_bytes: int
    retention_days: int
    config_sha256: str


def resolve_instance(root: Path, data_dir: Path, instance_id: str) -> Instance:
    """Read the profile and check that the host's variables describe the same instance."""
    return describe_instance(root, data_dir, instance_id, load_config(root, instance_id))


def describe_instance(
    root: Path, data_dir: Path, instance_id: str, config: dict[str, Any]
) -> Instance:
    """How this host reaches the instance of a profile that is already loaded."""
    access = config["access"]
    endpoint: str = access["endpoints"][0]
    url = os.environ.get(URL_VARIABLE) or endpoint.removesuffix(API_PATH)
    ca_file = _ca_file(root, data_dir)
    fingerprint = "" if ca_file is None else ca_sha256(ca_file)
    check_access(INSTANCES / f"{instance_id}.yaml", access, url, fingerprint)
    expected = os.environ.get(CA_DIGEST_VARIABLE, "").replace(":", "").lower()
    if expected and expected != fingerprint:
        raise AccessError(f"{CA_VARIABLE} does not have the fingerprint in {CA_DIGEST_VARIABLE}")
    budget = access["request_budget"]
    return Instance(
        instance_id=instance_id,
        source_id=config["identity"]["source_id"],
        url=url.rstrip("/"),
        ca_file=ca_file,
        token_file=_file(root, access["auth_env"], data_dir / SECRETS / "token"),
        timeout_seconds=budget["timeout_seconds"],
        max_response_bytes=budget["max_response_bytes"],
        retention_days=config["raw"]["retention_days"],
        config_sha256=digest(config),
    )


def _ca_file(root: Path, data_dir: Path) -> Path | None:
    """The named CA file, or the default one when this host has it."""
    path = _file(root, CA_VARIABLE, data_dir / SECRETS / "root-ca.crt")
    return path if os.environ.get(CA_VARIABLE) or path.is_file() else None


def ca_sha256(path: Path) -> str:
    """The SHA-256 fingerprint of the first certificate in a PEM file."""
    try:
        head, end, _ = path.read_text(encoding="utf-8").partition(CERTIFICATE_END)
        start = head.index("-----BEGIN CERTIFICATE-----")
        der = ssl.PEM_cert_to_DER_cert(head[start:] + end)
    except (OSError, ValueError) as error:
        raise AccessError(f"{path}: no readable CA certificate ({CA_VARIABLE})") from error
    return hashlib.sha256(der).hexdigest()


def _file(root: Path, variable: str, default: Path) -> Path:
    return root / (os.environ.get(variable) or default)
