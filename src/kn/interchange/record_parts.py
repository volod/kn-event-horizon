"""The source records that a counterpart object is read as.

An import reads the metadata of an object apart from its list, often much later. What the metadata holds is
a source record of its own, `<resource>:<pk>/metadata`, beside the one of the object, `<resource>:<pk>`.
Both describe one object, so together they state one reading.
"""

import re

from kn.identity.model import SourceKey

# The record that holds the KN fields in the metadata of an object. No listing returns them.
METADATA_PART = "/metadata"
_METADATA = re.compile(rf"([a-z_]+:[0-9]+){METADATA_PART}")


def whole_object(record: SourceKey) -> SourceKey:
    """The record of the object whose metadata this one holds. Any other record stands for itself."""
    found = _METADATA.fullmatch(record.key)
    return record if found is None else SourceKey(source=record.source, key=found.group(1))
