"""Readable source of the committed interchange ODCS document.

`contracts/interchange/0.1.0/contract.odcs.json` is this document in canonical artifact JSON.
"""

from typing import Any

from kn.interchange.model import CONTRACT_VERSION
from tests.interchange.contract_definitions import (
    _attribute,
    _identifier,
    _lifecycle,
    _object_class,
    _provenance,
    _validity,
    _verification,
)
from tests.interchange.contract_package_defs import (
    _counts,
    _excluded,
    _field,
    _file,
    _filter,
    _loss,
    _rights,
    _scope,
)
from tests.interchange.contract_records import (
    _manifest,
    _object,
    _observation,
    _relation,
    _report,
)

_BODIES = {
    "identifier": _identifier,
    "identity_attribute": _attribute,
    "provenance": _provenance,
    "validity": _validity,
    "verification": _verification,
    "lifecycle": _lifecycle,
    "object_class": _object_class,
    "field": _field,
    "rights": _rights,
    "file_entry": _file,
    "excluded_count": _excluded,
    "loss_item": _loss,
    "filter": _filter,
    "scope": _scope,
    "counts": _counts,
    "object_record": _object,
    "observation_record": _observation,
    "relation_record": _relation,
    "package_manifest": _manifest,
    "loss_report": _report,
}
_ELEMENTS = (
    ("identifier", "definition"),
    ("identity_attribute", "definition"),
    ("provenance", "definition"),
    ("validity", "definition"),
    ("verification", "definition"),
    ("lifecycle", "definition"),
    ("object_class", "definition"),
    ("field", "definition"),
    ("rights", "definition"),
    ("file_entry", "definition"),
    ("excluded_count", "definition"),
    ("loss_item", "definition"),
    ("filter", "definition"),
    ("scope", "definition"),
    ("counts", "definition"),
    ("object_record", "document"),
    ("observation_record", "document"),
    ("relation_record", "document"),
    ("package_manifest", "document"),
    ("loss_report", "document"),
)


def build_contract() -> dict[str, Any]:
    """The ODCS profile the interchange compiler accepts and lint checks."""
    return {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": "kn.interchange",
        "name": "KN interchange",
        "version": CONTRACT_VERSION,
        "status": "active",
        "description": {
            "purpose": "Versioned object, observation, relation and package records.",
            "limitations": "Compilation emits JSON Schema only. Export and import are separate.",
        },
        "customProperties": [
            {
                "property": "kn.interchange",
                "value": {"exposed": True, "compatibility": "stable"},
            }
        ],
        "schema": [_element(name, kind) for name, kind in _ELEMENTS],
    }


def _element(name: str, physical: str) -> dict[str, Any]:
    description, properties = _BODIES[name]()
    return {
        "name": name,
        "logicalType": "object",
        "physicalType": physical,
        "description": description,
        "properties": properties,
    }
