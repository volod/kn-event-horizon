"""Classification fields: a source states the concepts of one scheme for an object in one field.

The field ID names the scheme, so a new scheme needs its vocabulary rows and no contract field. The
claims of such a field become the entity tags of the object (`kn.review.tags`).
"""

from collections.abc import Iterable
from functools import cache

import sqlalchemy as sa

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.contracts.sqlalchemy import metadata
from kn.evidence.policy import UpdatePolicy
from kn.semantic.structure import semantic_contract

PREFIX = "classification."
# The contract field that declares the update policy of every classification field.
DECLARED_BY = "semantic.entity_tags.concept_id"


@cache
def tag_table() -> sa.Table:
    """The entity tags: one row per object, concept, source record and method."""
    return metadata(semantic_contract()).tables["semantic.entity_tags"]


def classification_field(scheme_id: str) -> str:
    return PREFIX + scheme_id


def classified_scheme(field_id: str) -> str | None:
    """The concept scheme of a classification field, or none for any other field."""
    return field_id.removeprefix(PREFIX) if field_id.startswith(PREFIX) else None


def qualifies(scheme_id: str, concept_id: str) -> bool:
    """Whether a concept ID is in the namespace of a scheme. Every concept of the scheme is."""
    namespace, _, code = scheme_id.rpartition(".")
    return bool(namespace and code) and concept_id.startswith(namespace + ".")


def classification_policy(contracts: Iterable[Contract]) -> UpdatePolicy | None:
    """The declared policy of every classification field, when these contracts have entity tags."""
    return next(
        (
            UpdatePolicy.model_validate(extensions(field)["updatePolicy"])
            for contract in contracts
            for table in contract.tables
            for field in table.fields
            if field.field_id == DECLARED_BY
        ),
        None,
    )
