"""Store one export plan under `$DATA_DIR/exchange/inventree/<plan-id>/`."""

import json
import os
from pathlib import Path

from kn.contracts.exports import artifact_json
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import ExportPlan, plan_from_document
from kn.interchange.ledger.keys import digest

PLAN_ROOT = Path("exchange") / "inventree"
PLAN_NAME = "plan.json"


def save_plan(data_dir: Path, plan: ExportPlan) -> Path:
    """Write the plan. The same document keeps the same path and the same bytes."""
    body = artifact_json(plan.document()).encode("ascii")
    directory = data_dir / PLAN_ROOT / plan.plan_id
    path = directory / PLAN_NAME
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_file() and path.read_bytes() == body:
        return path
    temporary = directory / f".{PLAN_NAME}.partial"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        os.write(descriptor, body)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    return path


def load_plan(data_dir: Path, plan_id: str) -> ExportPlan:
    """Read a stored plan and refuse one whose bytes are not the ID."""
    path = data_dir / PLAN_ROOT / plan_id / PLAN_NAME
    if path.parent != data_dir / PLAN_ROOT / plan_id or not path.is_file():
        raise ExportError("configuration", "no export plan with that ID")
    document = json.loads(path.read_text(encoding="ascii"))
    if not isinstance(document, dict) or digest(document) != plan_id:
        raise ExportError("payload_invalid", "the plan file does not match its ID")
    return plan_from_document(document)
