"""The concepts of a reviewed scheme, read from the packaged vocabulary without a database."""

import json

from kn.semantic.seeds import RESOURCES


def reviewed_concepts(scheme_id: str) -> tuple[str, ...]:
    """The concept IDs of one scheme in ID order, or none when no reviewed vocabulary has it."""
    path = RESOURCES / f"{scheme_id.partition('.')[0]}.json"
    if not path.is_file():
        return ()
    rows = json.loads(path.read_bytes())["snapshot"].get("concepts", [])
    return tuple(sorted(str(row["id"]) for row in rows if row["scheme_id"] == scheme_id))
