"""Definition elements of the interchange ODCS source."""

from typing import Any

from kn.interchange.model import (
    ATTRIBUTIONS,
    AUTHORITIES,
    LIFECYCLE_STATES,
    PURPOSES,
    VERIFICATION_SCOPES,
)
from kn.keys.forms import KN_ID_PATTERN
from kn.keys.registry import DIGEST_PATTERN, pattern
from tests.interchange.contract_nodes import (
    FIELD_ID,
    LICENCE,
    NAMESPACE,
    NATIVE,
    NORMALIZER,
    PRODUCER,
    RECORD_VERSION,
    REVIEWER,
    TERM_ID,
    URI,
    _stamp,
    _strings,
    _text,
)


def _identifier() -> tuple[str, list[dict[str, Any]]]:
    return (
        "An identifier published by an authority.",
        [
            _text(
                "identifier",
                "namespace",
                required=True,
                description="Identifier namespace.",
                pattern=NAMESPACE,
            ),
            _text(
                "identifier",
                "native_id",
                required=True,
                description="Native identifier.",
                pattern=NATIVE,
            ),
            _text(
                "identifier",
                "authority",
                required=True,
                description="Authority of this identifier.",
                enum=AUTHORITIES,
            ),
            _stamp(
                "identifier",
                "valid_from",
                required=False,
                description="Validity start, when bounded.",
            ),
            _stamp(
                "identifier", "valid_to", required=False, description="Validity end, when bounded."
            ),
        ],
    )


def _attribute() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One identity attribute and the normalizer that published it.",
        [
            _text(
                "attribute",
                "field_id",
                required=True,
                description="Identity attribute field.",
                pattern=FIELD_ID,
            ),
            _text(
                "attribute",
                "normalizer",
                required=True,
                description="Profile normalizer.",
                pattern=NORMALIZER,
            ),
            _text(
                "attribute", "original", required=True, description="Value as published.", minimum=1
            ),
            _text(
                "attribute", "normalized", required=True, description="Normalized value.", minimum=1
            ),
        ],
    )


def _provenance() -> tuple[str, list[dict[str, Any]]]:
    return (
        "The claim that states one field, by its producer instance, key and record version.",
        [
            _text(
                "provenance",
                "claim_key",
                required=True,
                description="Claim key of the producer instance.",
                pattern=pattern("claim"),
            ),
            _text(
                "provenance",
                "producer_instance_id",
                required=True,
                description="Instance that produced the claim; an importer never replaces it.",
                pattern=PRODUCER,
            ),
            _text(
                "provenance",
                "origin_uri",
                required=True,
                description="Redacted origin URI.",
                pattern=URI,
            ),
            _stamp("provenance", "fetched_at", required=True, description="Fetch time."),
            _text(
                "provenance",
                "licence",
                required=True,
                description="Licence token.",
                pattern=LICENCE,
            ),
            _text(
                "provenance",
                "record_version",
                required=True,
                description="Record version at the source.",
                pattern=RECORD_VERSION,
            ),
        ],
    )


def _validity() -> tuple[str, list[dict[str, Any]]]:
    return (
        "A half-open validity interval. At least one end is set.",
        [
            _stamp("validity", "valid_from", required=True, description="Interval start, or null."),
            _stamp("validity", "valid_to", required=True, description="Interval end, or null."),
        ],
    )


def _object_class() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One validity interval of an entity class of the object.",
        [
            _text(
                "object_class",
                "class",
                required=True,
                description=(
                    "Entity class. An object can have classes that this contract does not list."
                ),
                pattern=TERM_ID,
            ),
            _stamp(
                "object_class", "valid_from", required=True, description="Start of the validity."
            ),
            _stamp(
                "object_class",
                "valid_to",
                required=True,
                description="End of the validity, or null while the object has the class.",
            ),
        ],
    )


def _verification() -> tuple[str, list[dict[str, Any]]]:
    return (
        "A complete human-verification stamp. Omit the object when the target is unverified.",
        [
            _text(
                "verification",
                "attribution",
                required=True,
                description="Local acceptance or an external assessment.",
                enum=ATTRIBUTIONS,
            ),
            _text(
                "verification",
                "scope",
                required=True,
                description="Record or field target.",
                enum=VERIFICATION_SCOPES,
            ),
            _text(
                "verification",
                "purpose",
                required=True,
                description="Verification purpose.",
                enum=PURPOSES,
            ),
            _text(
                "verification",
                "target_version",
                required=True,
                description="Digest of the exact target version.",
                pattern=DIGEST_PATTERN,
            ),
            _stamp(
                "verification", "human_verified_at", required=True, description="Verification time."
            ),
            _text(
                "verification",
                "human_verified_by",
                required=True,
                description="Human reviewer.",
                pattern=REVIEWER,
            ),
            _text(
                "verification",
                "human_verification_decision_id",
                required=True,
                description="Decision digest.",
                pattern=DIGEST_PATTERN,
            ),
            _text(
                "verification",
                "field_id",
                required=False,
                description="Field target. Omit it on a record stamp.",
                pattern=FIELD_ID,
            ),
        ],
    )


def _lifecycle() -> tuple[str, list[dict[str, Any]]]:
    return (
        "Identity lifecycle. Retired and merged objects stay addressable.",
        [
            _text(
                "lifecycle",
                "state",
                required=True,
                description="Lifecycle state.",
                enum=LIFECYCLE_STATES,
            ),
            _strings(
                "lifecycle",
                "redirects",
                required=True,
                description="Successor KN IDs. Empty unless merged or split.",
                pattern=KN_ID_PATTERN,
                unique=True,
            ),
        ],
    )
