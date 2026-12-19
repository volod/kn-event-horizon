"""How this host reaches one InvenTree instance: its reviewed profile and the host's variables.

The profile is tracked and holds no secret. The CA file, its fingerprint and the token file belong
to the host. For an instance such as the owner's they come from the KN_INVENTREE_* variables. KN's
own stacks (kn-inventree-dev, -test and -candidate) keep theirs in the stack's directory under
DATA_DIR and are reached at the profile's endpoint, so one shell reaches both kinds without editing
.env (docs/guide/inventree-instance.md).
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
# The instances that KN runs itself (scripts/shared/inventree-stacks.sh), each under
# DATA_DIR/<instance without "kn-">/secrets/.
KN_STACKS = frozenset({"kn-inventree-dev", "kn-inventree-test", "kn-inventree-candidate"})
STACK_PREFIX = "kn-"
STACK_SECRETS = "secrets"
CA_NAME = "root-ca.crt"
TOKEN_NAME = "token"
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
    stack = stack_secrets(data_dir, instance_id)
    if stack is None:
        url = os.environ.get(URL_VARIABLE) or endpoint.removesuffix(API_PATH)
        ca_file = _ca_file(root, data_dir)
        expected = os.environ.get(CA_DIGEST_VARIABLE, "").replace(":", "").lower()
        token_file = _file(root, access["auth_env"], data_dir / SECRETS / TOKEN_NAME)
    else:
        # No variable applies: in .env they describe another instance, such as the owner's.
        url, ca_file, expected = endpoint.removesuffix(API_PATH), stack / CA_NAME, ""
        token_file = stack / TOKEN_NAME
    fingerprint = "" if ca_file is None else ca_sha256(ca_file)
    check_access(INSTANCES / f"{instance_id}.yaml", access, url, fingerprint)
    if expected and expected != fingerprint:
        raise AccessError(f"{CA_VARIABLE} does not have the fingerprint in {CA_DIGEST_VARIABLE}")
    budget = access["request_budget"]
    return Instance(
        instance_id=instance_id,
        source_id=config["identity"]["source_id"],
        url=url.rstrip("/"),
        ca_file=ca_file,
        token_file=token_file,
        timeout_seconds=budget["timeout_seconds"],
        max_response_bytes=budget["max_response_bytes"],
        retention_days=config["raw"]["retention_days"],
        config_sha256=digest(config),
    )


def stack_secrets(data_dir: Path, instance_id: str) -> Path | None:
    """The secrets directory of one of KN's own stacks; None for any other instance."""
    if instance_id not in KN_STACKS:
        return None
    return data_dir / instance_id.removeprefix(STACK_PREFIX) / STACK_SECRETS


def _ca_file(root: Path, data_dir: Path) -> Path | None:
    """The named CA file, or the default one when this host has it."""
    path = _file(root, CA_VARIABLE, data_dir / SECRETS / CA_NAME)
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
