"""How an adapter profile maps InvenTree resources to interchange classes and field IDs.

A resource is bound to one KN object through its interchange class. The exchange ledger keys a field
owner by resource and field ID, so each mapped field names its default owner. Records that a
resource also yields, such as the availability of an offer, are read only: the ledger has no
binding for them. Categories and tags have no interchange field: `semantic` names the native
fields that an import reads as concepts and entity tags.
"""

from typing import Literal, Self

from pydantic import Field, model_validator

from kn.interchange.model import ClassId, FieldId
from kn.review.model import Frozen, Text

KEY = "pk"

type Owner = Literal["kn", "counterpart"]
# full_listing: list everything and compare record hashes. updated_descending: list newest first by
# an update time and stop at the last one seen. Only a full listing shows that an object is gone.
type CursorStrategy = Literal["full_listing", "updated_descending"]
# Where the KN ID is kept besides the exchange ledger, which always holds the binding.
type BindingLocation = Literal["none", "ledger", "metadata"]
# Which objects KN may write: every bound one, one that KN created, or a parameter whose template
# KN created.
type WriteScope = Literal["bound", "created_by_kn", "template_created_by_kn"]


class FieldMapping(Frozen):
    """One counterpart field and the interchange field that it holds."""

    native: Text
    field_id: FieldId
    owner: Owner
    # For a flag: the enum values that it stands for. An import of a set flag gives the first one.
    values: tuple[Text, ...] = ()
    # The value is the key of an object of this resource.
    reference: Text | None = None
    # The referenced object is not the value itself: it is this field of the value.
    via: FieldId | None = None
    # Decimal places that the counterpart stores. A number rounded to them is an echo.
    scale: int | None = Field(default=None, ge=0, strict=True)
    # False when the list response has the field and the schema does not declare it there, so a
    # schema diff cannot see a change.
    declared: bool = True

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.via is not None and self.reference is None:
            raise ValueError("only a reference goes through another field")
        return self


class Unmapped(Frozen):
    """Counterpart fields without an interchange field. KN never updates them."""

    native: tuple[Text, ...] = Field(min_length=1)
    reason: Text
    # KN sets the fields once, when it creates the object.
    on_create: bool = False


class Derived(Frozen):
    """A second record that one counterpart object yields on import."""

    class_id: ClassId
    fields: tuple[FieldMapping, ...] = Field(min_length=1)
    constants: dict[FieldId, Text] = Field(default_factory=dict)


class Subject(Frozen):
    """The object that a price break, a parameter or an attachment belongs to."""

    native: Text
    # Either always one resource, or the resource that a type field names.
    resource: Text | None = None
    type_native: Text | None = None
    types: dict[Text, Text] = Field(default_factory=dict)

    @property
    def resources(self) -> tuple[str, ...]:
        return tuple(self.types) if self.resource is None else (self.resource,)

    @property
    def natives(self) -> tuple[str, ...]:
        return (self.native,) if self.type_native is None else (self.native, self.type_native)

    @model_validator(mode="after")
    def shape(self) -> Self:
        typed = self.type_native is not None
        if typed != bool(self.types) or typed == (self.resource is not None):
            raise ValueError("name one resource, or a type field and its values")
        return self


class Cursor(Frozen):
    strategy: CursorStrategy
    field: Text | None = None

    @model_validator(mode="after")
    def shape(self) -> Self:
        if (self.strategy == "updated_descending") != (self.field is not None):
            raise ValueError("an update cursor, and only one, names its field")
        return self


class Capabilities(Frozen):
    """What KN may do with a resource once an instance's owner has approved writes."""

    create: bool = False
    update: bool = False
    scope: WriteScope = "bound"


class ResourceMapping(Frozen):
    """One exchanged resource. Every field that KN reads is mapped or has a reason."""

    resource: Text
    endpoint: Text
    key: Text = KEY
    # The classes a bound object can have. A resource with mapped fields has exactly one.
    classes: tuple[ClassId, ...] = ()
    binding: BindingLocation
    # The {model} of the metadata endpoint.
    model: Text | None = None
    cursor: Cursor
    capabilities: Capabilities = Capabilities()
    subject: Subject | None = None
    fields: tuple[FieldMapping, ...] = ()
    constants: dict[FieldId, Text] = Field(default_factory=dict)
    # Fields of the bound object that KN keeps in a parameter or in the object's metadata.
    parameters: tuple[FieldId, ...] = ()
    metadata: tuple[FieldId, ...] = ()
    derived: tuple[Derived, ...] = ()
    unmapped: tuple[Unmapped, ...] = ()
    # Native fields KN reads as concepts, tags, or the objects they classify.
    semantic: tuple[Text, ...] = ()
    # Extra list query parameters, such as tags=true.
    query: dict[Text, Text] = Field(default_factory=dict)

    @property
    def class_id(self) -> str | None:
        """The class of the mapped fields."""
        return self.classes[0] if len(self.classes) == 1 else None

    @property
    def mappings(self) -> tuple[FieldMapping, ...]:
        """The fields of the bound object and of every derived record."""
        return (*self.fields, *(item for record in self.derived for item in record.fields))

    @model_validator(mode="after")
    def shape(self) -> Self:
        held = self.fields or self.constants or self.parameters or self.metadata
        if held and len(self.classes) != 1:
            raise ValueError("a resource with mapped fields has one class")
        if (self.binding == "metadata") != (self.model is not None):
            raise ValueError("a metadata binding, and only one, names its model")
        if (self.binding == "none") != (not self.classes):
            raise ValueError("a resource with a class, and only one, has a binding")
        if self.metadata and self.binding != "metadata":
            raise ValueError("only a resource with metadata keeps fields there")
        return self


class ExcludedResource(Frozen):
    """A resource of the schema snapshot that KN does not exchange."""

    resource: Text
    reason: Text


class Loss(Frozen):
    """Interchange fields that InvenTree cannot hold."""

    fields: tuple[FieldId, ...] = Field(min_length=1)
    reason: Text
    # The fields have a carrier, and the reason says when a value is not sent all the same.
    partial: bool = False
