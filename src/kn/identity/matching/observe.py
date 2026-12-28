"""Mapped observations accepted from trusted source adapters."""

from typing import Self

from pydantic import Field, model_validator

from kn.identity.issuers import canonicalize
from kn.identity.model import KnId, SourceKey
from kn.review.model import Frozen, Instant, Text, digest


class Key(Frozen):
    namespace: Text
    issuer: Text
    value: Text

    @model_validator(mode="after")
    def valid_identifier(self) -> Self:
        canonicalize(self)
        return self

    @property
    def parts(self) -> tuple[str, str, str]:
        return self.namespace, self.issuer, self.value


class Reading(Frozen):
    field_id: Text
    value: Text
    # The record of the object that `value` names, when its source states an ID of its own. Then the
    # engine replaces `value` with the object of this instance, and `stated` keeps the source's ID.
    named: SourceKey | None = Field(default=None, exclude_if=lambda value: value is None)
    stated: Text | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def source_value(self) -> str:
        return self.value if self.stated is None else self.stated


class Observation(Frozen):
    record: SourceKey
    version: Text
    observed_at: Instant
    attributes: tuple[Reading, ...] = ()
    authoritative: tuple[Key, ...] = ()
    aliases: tuple[KnId, ...] = ()

    @model_validator(mode="after")
    def unique_inputs(self) -> Self:
        if len({item.field_id for item in self.attributes}) != len(self.attributes):
            raise ValueError("duplicate identity observation fields")
        if len({(item.namespace, item.value) for item in self.authoritative}) != len(
            self.authoritative
        ):
            raise ValueError("duplicate authoritative identifier observations")
        return self

    def fingerprint(self, profile_digest: str) -> str:
        """The request digest. It holds the values of the source, which no later merge changes."""
        return digest(
            {
                "record": self.record.model_dump(mode="json"),
                "version": self.version,
                "observed_at": self.observed_at.isoformat(),
                "attributes": sorted(
                    (part.field_id, part.source_value) for part in self.attributes
                ),
                "authoritative": sorted(key.parts for key in self.authoritative),
                "aliases": sorted(set(self.aliases)),
                "profile_digest": profile_digest,
            }
        )
