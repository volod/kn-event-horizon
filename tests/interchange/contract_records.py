"""Record and package elements of the interchange ODCS source."""

from typing import Any

from kn.interchange.model import (
    EXCLUSION_REASONS,
    PACKAGE_KINDS,
)
from kn.keys.forms import KN_ID_PATTERN
from kn.keys.registry import DIGEST_PATTERN
from tests.interchange.contract_nodes import (
    CLASS_ID,
    PRODUCER,
    _ref,
    _refs,
    _stamp,
    _text,
    _version,
)


def _fields(owner: str) -> dict[str, Any]:
    return _refs(owner, "fields", "field", required=True, description="Fields on this record.")


def _record_verification(owner: str) -> dict[str, Any]:
    return _ref(
        owner,
        "verification",
        "verification",
        required=False,
        description="Record verification stamp.",
    )


def _object() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One identity object, including retired and merged objects.",
        [
            _version("object"),
            _text(
                "object", "kn_id", required=True, description="Object KN ID.", pattern=KN_ID_PATTERN
            ),
            _text(
                "object",
                "class",
                required=True,
                description=(
                    "The class of this record. An object has one record for each of its classes."
                ),
                pattern=CLASS_ID,
            ),
            _refs(
                "object",
                "classes",
                "object_class",
                required=True,
                description=(
                    "Every class of the object with its validity, also the classes that have ended."
                ),
                minimum=1,
            ),
            _ref(
                "object", "lifecycle", "lifecycle", required=True, description="Identity lifecycle."
            ),
            _refs(
                "object",
                "identifiers",
                "identifier",
                required=True,
                description="Published identifiers.",
            ),
            _refs(
                "object",
                "identity_attributes",
                "identity_attribute",
                required=True,
                description="Identity attributes, including one blocking key.",
                minimum=1,
            ),
            _fields("object"),
            _record_verification("object"),
        ],
    )


def _observation() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One observation of a subject object.",
        [
            _version("observation"),
            _text(
                "observation",
                "class",
                required=True,
                description="Observation class.",
                pattern=CLASS_ID,
            ),
            _text(
                "observation",
                "subject_kn_id",
                required=True,
                description="Subject KN ID.",
                pattern=KN_ID_PATTERN,
            ),
            _text(
                "observation",
                "subject_class",
                required=True,
                description="Subject class.",
                pattern=CLASS_ID,
            ),
            _fields("observation"),
            _record_verification("observation"),
        ],
    )


def _relation() -> tuple[str, list[dict[str, Any]]]:
    return (
        "One relation between two objects.",
        [
            _version("relation"),
            _text(
                "relation", "class", required=True, description="Relation class.", pattern=CLASS_ID
            ),
            _text(
                "relation",
                "relation_type",
                required=True,
                description="Relation type.",
                pattern=CLASS_ID,
            ),
            _text(
                "relation",
                "source_kn_id",
                required=True,
                description="Source KN ID.",
                pattern=KN_ID_PATTERN,
            ),
            _text(
                "relation",
                "source_class",
                required=True,
                description="Source class.",
                pattern=CLASS_ID,
            ),
            _text(
                "relation",
                "target_kn_id",
                required=True,
                description="Target KN ID.",
                pattern=KN_ID_PATTERN,
            ),
            _text(
                "relation",
                "target_class",
                required=True,
                description="Target class.",
                pattern=CLASS_ID,
            ),
            _fields("relation"),
            _record_verification("relation"),
        ],
    )


def _manifest() -> tuple[str, list[dict[str, Any]]]:
    return (
        "A full snapshot or a delta since a watermark.",
        [
            _version("manifest"),
            _text(
                "manifest", "kind", required=True, description="Full or delta.", enum=PACKAGE_KINDS
            ),
            _text(
                "manifest",
                "contract_digest",
                required=True,
                description="Digest of the contract this package names.",
                pattern=DIGEST_PATTERN,
            ),
            _text(
                "manifest",
                "producer_instance_id",
                required=True,
                description="Producer instance.",
                pattern=PRODUCER,
            ),
            _stamp("manifest", "as_of", required=True, description="Snapshot time."),
            _text(
                "manifest",
                "watermark",
                required=True,
                description="Delta watermark, or null for a full package.",
                minimum=1,
                maximum=200,
            ),
            _ref("manifest", "scope", "scope", required=True, description="Package scope."),
            _ref("manifest", "counts", "counts", required=True, description="Package counts."),
            _refs(
                "manifest",
                "excluded_counts",
                "excluded_count",
                required=True,
                description="Exclusion counts, one for each reason.",
                minimum=len(EXCLUSION_REASONS),
                maximum=len(EXCLUSION_REASONS),
            ),
            _refs(
                "manifest",
                "files",
                "file_entry",
                required=True,
                description="Package files, in path order.",
            ),
            _ref("manifest", "rights", "rights", required=True, description="Rights profile."),
            _text(
                "manifest",
                "generator_digest",
                required=True,
                description="Generator digest.",
                pattern=DIGEST_PATTERN,
            ),
            _text(
                "manifest",
                "loss_report_sha256",
                required=True,
                description="SHA-256 of the loss report artifact, including its trailing newline.",
                pattern=DIGEST_PATTERN,
            ),
        ],
    )


def _report() -> tuple[str, list[dict[str, Any]]]:
    return (
        "Losses a package reports. An empty list is a package with no loss.",
        [
            _version("report"),
            _refs("report", "items", "loss_item", required=True, description="Loss items."),
        ],
    )
