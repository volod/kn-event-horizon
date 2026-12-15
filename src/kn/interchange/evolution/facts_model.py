"""Counterpart schema-fact documents and the adapter profile that limits a diff."""

from pathlib import Path
from typing import Self

from pydantic import ValidationError, model_validator

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.review.model import Frozen


class ApiField(Frozen):
    """One counterpart field. `id` stays put when the wire name changes."""

    name: str
    type: str
    id: str = ""
    format: str | None = None
    required: bool = False
    required_on_create: bool = False
    read_only: bool = False
    nullable: bool = False
    enum: tuple[str, ...] = ()
    documentation: str = ""

    @model_validator(mode="after")
    def fill_id(self) -> Self:
        if not self.id:
            return self.model_copy(update={"id": self.name})
        return self


class ApiFilter(Frozen):
    name: str
    type: str = "string"
    id: str = ""

    @model_validator(mode="after")
    def fill_id(self) -> Self:
        if not self.id:
            return self.model_copy(update={"id": self.name})
        return self


class ApiOperation(Frozen):
    operation: str
    method: str
    path: str
    pagination: str | None = None
    authentication: str | None = None
    fields: tuple[ApiField, ...] = ()
    filters: tuple[ApiFilter, ...] = ()


class ApiResource(Frozen):
    resource: str
    operations: tuple[ApiOperation, ...] = ()


class SchemaSnapshot(Frozen):
    """Reviewed schema facts for one counterpart API version."""

    api_version: str
    digest: str = ""
    resources: tuple[ApiResource, ...] = ()


class MappedOperation(Frozen):
    resource: str
    operation: str
    fields: tuple[str, ...] = ()
    filters: tuple[str, ...] = ()


class AdapterProfile(Frozen):
    """The counterpart operations, fields, and filters an adapter maps."""

    operations: tuple[MappedOperation, ...]


def load_snapshot(path: Path) -> SchemaSnapshot:
    """Load one normalized schema snapshot."""
    return _load(SchemaSnapshot, path, "use a schema snapshot")


def load_profile(path: Path) -> AdapterProfile:
    """Load the adapter profile that limits a schema diff."""
    return _load(AdapterProfile, path, "use an adapter profile")


def _load[Model: Frozen](model: type[Model], path: Path, hint: str) -> Model:
    try:
        loaded: Model = model.model_validate(read_document(path))
    except ValidationError:
        raise ContractError((), "snapshot", hint) from None
    return loaded
