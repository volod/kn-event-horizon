"""Rerun a scenario with every derived key replaced, as a change of key scheme would replace it.

Content keys come from `kn.keys.registry.derive`, and version IDs and journal event IDs from
`kn.review.model.digest`. A scheme salts both, so each key gets another value and another sort
position while the content stays the same. A salted key keeps the form of its kind, because every
place that takes a key checks that form. Build the scenario inside `keys_from`, and compare outcomes
by label.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from kn_ontology.keys import version_digest

from kn.keys import registry
from kn.review import model
from tests import sample_keys

ORIGINAL = "original"
# A decision between two tied keys keeps its outcome under all of these about once in 256 cases.
SCHEMES = (ORIGINAL, *(f"scheme-{number}" for number in range(1, 9)))


class _Salted:
    """The key space of one scheme: the real one validates the fields, and the scheme renames."""

    def __init__(self, scheme: str) -> None:
        self.scheme = scheme
        self.real = registry.key_space()

    def derive(self, label: str, fields: Mapping[str, object]) -> SimpleNamespace:
        text = self.real.derive(label, fields).text
        return SimpleNamespace(text=sample_keys.sample_key(label, f"{self.scheme}/{text}"))


@contextmanager
def keys_from(scheme: str) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        if scheme != ORIGINAL:
            salted = _Salted(scheme)
            patch.setattr(model, "version_digest", lambda value: version_digest([scheme, value]))
            patch.setattr(registry, "key_space", lambda: salted)
        yield


def archive_id(scheme: str, name: str) -> str:
    """An archive identity in the form that captures use; its order says nothing about time."""
    return sample_keys.archive_id(f"{scheme}/{name}")
