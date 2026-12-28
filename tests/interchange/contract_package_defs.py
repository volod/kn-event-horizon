"""Field, file, scope and loss definitions of the interchange ODCS source."""

from typing import Any

from kn.interchange.model import (
    CHANGES,
    EXCLUSION_REASONS,
    EXPORT_POLICIES,
    LOSS_KINDS,
    MEDIA_TYPES,
    MISSING_REASONS,
)
from kn.keys.forms import KN_ID_PATTERN
from kn.keys.registry import DIGEST_PATTERN
from tests.interchange.contract_nodes import (
    CLASS_ID,
    FIELD_ID,
    PATH,
    QUALIFIER,
    UNIT,
    _count,
    _prop,
    _ref,
    _refs,
    _strings,
    _text,
)


def _field() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One field on a record. A value and a missing reason never travel together.",
        [
            _text(
                "field",
                "field_id",
                required=True,
                description="Interchange field ID.",
                pattern=FIELD_ID,
            ),
            _text("field", "change", required=True, description="Field change.", enum=CHANGES),
            _text("field", "value", required=False, description="Stated value."),
            _text(
                "field",
                "missing_reason",
                required=False,
                description="Why a stated field has no value.",
                enum=MISSING_REASONS,
            ),
            _text(
                "field",
                "unit",
                required=False,
                description="Normalized unit of a quantity value.",
                pattern=UNIT,
            ),
            _text(
                "field",
                "qualifier",
                required=False,
                description="Value qualifier.",
                pattern=QUALIFIER,
            ),
            _prop(
                "field",
                "conditions",
                "object",
                required=False,
                description="Condition set of this reading, with or without a value.",
            ),
            _ref(
                "field",
                "validity",
                "validity",
                required=False,
                description="Validity of this value.",
            ),
            _ref(
                "field",
                "provenance",
                "provenance",
                required=False,
                description="Provenance of a stated field.",
            ),
            _ref(
                "field",
                "verification",
                "verification",
                required=False,
                description="Field verification stamp.",
            ),
        ],
    )


def _rights() -> tuple[str, list[dict[str, Any]]]:
    return (
        "Rights profile of a package.",
        [
            _text(
                "rights",
                "profile",
                required=True,
                description="Export policy.",
                enum=EXPORT_POLICIES,
            ),
            _text(
                "rights",
                "basis",
                required=False,
                description="Rights basis.",
                minimum=1,
                maximum=200,
            ),
            _text(
                "rights",
                "holder",
                required=False,
                description="Rights holder.",
                minimum=1,
                maximum=200,
            ),
        ],
    )


def _file() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One file inside a package.",
        [
            _text(
                "file", "path", required=True, description="Relative package path.", pattern=PATH
            ),
            _text(
                "file",
                "sha256",
                required=True,
                description="SHA-256 of the file bytes.",
                pattern=DIGEST_PATTERN,
            ),
            _text("file", "media_type", required=True, description="Media type.", enum=MEDIA_TYPES),
            _count("file", "count", required=True, description="Records in the file.", minimum=0),
            _text(
                "file",
                "class",
                required=False,
                description="Class carried by the file.",
                pattern=CLASS_ID,
            ),
        ],
    )


def _excluded() -> tuple[str, list[dict[str, Any]]]:
    return (
        "How many records a package left out for one reason.",
        [
            _text(
                "excluded",
                "reason",
                required=True,
                description="Exclusion reason.",
                enum=EXCLUSION_REASONS,
            ),
            _count("excluded", "count", required=True, description="Excluded records.", minimum=0),
        ],
    )


def _loss() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One reported loss. The export task owns when a loss is raised.",
        [
            _text("loss", "kind", required=True, description="Loss kind.", enum=LOSS_KINDS),
            _text(
                "loss", "reason", required=True, description="Loss reason.", minimum=1, maximum=200
            ),
            _count(
                "loss", "count", required=True, description="Affected records or fields.", minimum=1
            ),
            _text("loss", "class", required=False, description="Affected class.", pattern=CLASS_ID),
            _text(
                "loss",
                "kn_id",
                required=False,
                description="Affected object.",
                pattern=KN_ID_PATTERN,
            ),
            _text(
                "loss", "field_id", required=False, description="Affected field.", pattern=FIELD_ID
            ),
        ],
    )


def _filter() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One equality filter in a package scope.",
        [
            _text(
                "filter", "field_id", required=True, description="Filtered field.", pattern=FIELD_ID
            ),
            _text("filter", "equals", required=True, description="Required value."),
        ],
    )


def _scope() -> tuple[str, list[dict[str, Any]]]:
    return (
        "Classes and filters a package includes.",
        [
            _strings(
                "scope",
                "classes",
                required=True,
                description="Classes in scope.",
                pattern=CLASS_ID,
                unique=True,
            ),
            _refs("scope", "filters", "filter", required=True, description="Equality filters."),
        ],
    )


def _counts() -> tuple[str, list[dict[str, Any]]]:
    return (
        "Record and file counts.",
        [
            _count(
                "counts", "records", required=True, description="Records in the package.", minimum=0
            ),
            _count(
                "counts", "files", required=True, description="Files in the package.", minimum=0
            ),
        ],
    )
