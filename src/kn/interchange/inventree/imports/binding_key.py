"""The KN binding in an InvenTree object's plugin metadata: {"kn": {"kn_id", "binding_version"}}.

InvenTree copies metadata when a person duplicates an object, so a KN ID there proves nothing
without the ledger binding of exactly that object.
"""

from kn.interchange.inventree.imports.pages import Native

METADATA_KEY = "kn"
KN_ID = "kn_id"
BINDING_VERSION = "binding_version"


def stated_kn_id(metadata: Native) -> str | None:
    """The KN ID that the metadata claims, as text. An unreadable block claims an unknown one."""
    block = metadata.get(METADATA_KEY)
    if block is None:
        return None
    held = block.get(KN_ID) if isinstance(block, dict) else None
    return held if isinstance(held, str) else ""
