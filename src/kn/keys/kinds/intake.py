"""Kinds for records that enter KN: source records, staged packages and proposals.

Fields that no contract stores are declared in `LOGICAL_FIELDS` with their meaning.
"""

from typing import Final

from kn.keys.recipe import (
    ARCHIVE_ID,
    DIGEST,
    KN_ID,
    STAGED_FETCH,
    Recipe,
    member,
    optional,
)

LOGICAL_FIELDS: Final[dict[str, str]] = {
    "books.package.snapshot_identity": "Snapshot identity of a verified book package",
    "books.import.config_digest": "Digest of the source configuration of a staged import",
    "books.import.code_digest": "Digest of the import code and its reviewed vocabulary",
    "books.source.source_sha256": "SHA-256 of the scan that a book package describes",
    "books.proposal.archive_record_id": "Archive record of the package that makes the proposal",
    "books.proposal.kind": "Row kind of the proposal: scheme, concept, mapping or relation",
    "books.proposal.native_id": "Identifier of the proposed row in its package",
    "tracking.set_item.value_digest": "Version digest of a set member's canonical value",
    "tracking.set_item.conditions_digest": "Version digest of a set member's canonical conditions",
    "review.identity_item.kind": "Review item kind that an identity match opens",
    "review.request.request_id": "Request identifier that the client of a decision supplies",
    "interchange.package.producer": "Producer instance of an interchange package",
    "interchange.package.record_class": "Interchange class of a package record",
    "interchange.package.owner_kn_id": "Package KN ID that owns the record's claims",
    "interchange.package.target_kn_id": "Package KN ID at the other end of a relation",
    "interchange.package.conditions_digest": "Version digest of the record's condition sets",
}

KINDS: Final = (
    Recipe(
        0x200,
        STAGED_FETCH,
        "One staged book package, fetched from the operator and not from the archive.",
        (member("snapshot", "books.package.snapshot_identity", DIGEST),),
    ),
    Recipe(
        0x201,
        "srcrecord",
        "One record of a source, by the source's own key.",
        (
            member("source", "identity.source_records.source"),
            member("native_key", "identity.source_records.native_key"),
        ),
        table="kn.core.identity/source_records",
    ),
    Recipe(
        0x202,
        "setitem",
        "One member of a source set, by its value and conditions.",
        (
            member("value_sha256", "tracking.set_item.value_digest", DIGEST),
            member("conditions_sha256", "tracking.set_item.conditions_digest", DIGEST),
        ),
    ),
    Recipe(
        0x203,
        "bookproposal",
        "One scheme, concept, mapping or relation that an archived book package proposes.",
        (
            member("archive_record", "books.proposal.archive_record_id", ARCHIVE_ID),
            member("row_kind", "books.proposal.kind"),
            member("native_id", "books.proposal.native_id"),
        ),
    ),
    Recipe(
        0x204,
        "bookimport",
        "One staged import: a package under one configuration, code and vocabulary.",
        (
            member("snapshot", "books.package.snapshot_identity", DIGEST),
            member("config_sha256", "books.import.config_digest", DIGEST),
            member("code_sha256", "books.import.code_digest", DIGEST),
        ),
    ),
    Recipe(
        0x205,
        "booksource",
        "One scan that book packages describe.",
        (member("source_sha256", "books.source.source_sha256", DIGEST),),
    ),
    Recipe(
        0x206,
        "idreview",
        "One review item that an identity match opens.",
        (
            member("item_kind", "review.identity_item.kind"),
            member("match", "identity.matches.match_id", DIGEST),
        ),
    ),
    Recipe(
        0x207,
        "hvrequest",
        "One decision request of one reviewer, across retries.",
        (
            member("reviewer", "evidence.human_verification_decisions.reviewer"),
            member("request_id", "review.request.request_id"),
        ),
        table="kn.core.human_verification/human_verification_decisions",
    ),
    Recipe(
        0x208,
        "pkgrecord",
        "One record of an interchange package that carries no KN ID of its own.",
        (
            member("producer", "interchange.package.producer"),
            member("record_class", "interchange.package.record_class"),
            member("owner", "interchange.package.owner_kn_id", KN_ID),
            optional("target", "interchange.package.target_kn_id", KN_ID),
            optional("conditions_sha256", "interchange.package.conditions_digest", DIGEST),
        ),
    ),
)
