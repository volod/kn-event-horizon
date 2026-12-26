"""Rerun a scenario with every derived key replaced, as a change of key scheme would replace it.

Every content key, record ID, version ID and journal event ID comes from `kn.review.model.digest`.
A scheme salts that digest, so each key gets another value and another sort position while the
content stays the same. Build the scenario inside `keys_from`, and compare outcomes by label.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import NAMESPACE_URL, uuid5

import pytest
from kn_ontology.keys import version_digest

from kn.review import model

ORIGINAL = "original"
# A decision between two tied keys keeps its outcome under all of these about once in 256 cases.
SCHEMES = (ORIGINAL, *(f"scheme-{number}" for number in range(1, 9)))


@contextmanager
def keys_from(scheme: str) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        if scheme != ORIGINAL:
            patch.setattr(model, "version_digest", lambda value: version_digest([scheme, value]))
        yield


def archive_id(scheme: str, name: str) -> str:
    """An archive identity in the form that captures use; its order says nothing about time."""
    return uuid5(NAMESPACE_URL, f"{scheme}/{name}").urn
