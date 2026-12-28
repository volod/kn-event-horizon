"""Kinds of the evidence contract.

A recipe leaves out what another member already fixes. A claim embeds its evidence key, so it does
not repeat the source, fetch and origin of that evidence. A fact version embeds its fact.
"""

from typing import Final

from kn_ontology.contracts.key_registry import Member

from kn.keys.recipe import (
    ARCHIVE_ID,
    DIGEST,
    FETCH,
    FLAG,
    INSTANT,
    KN_ID,
    NUMBER,
    Daily,
    Recipe,
    key,
    member,
    optional,
)

_CONTRACT: Final = "kn.core.evidence"


def _period(table: str, *names: str) -> tuple[Member, ...]:
    """Optional times with the precision that their source states."""
    return tuple(
        item
        for name in names
        for item in (
            optional(_at(name), f"evidence.{table}.{_at(name)}", INSTANT),
            optional(f"{name}_precision", f"evidence.{table}.{name}_precision"),
        )
    )


def _at(name: str) -> str:
    return name if name.startswith("valid") else f"{name}_at"


EVIDENCE: Final = (
    member("source", "evidence.evidence_records.source_id"),
    member("fetch", "evidence.evidence_records.fetch_id", FETCH),
    optional("archive_record", "evidence.evidence_records.archive_record_id", ARCHIVE_ID),
    member("origin_uri", "evidence.evidence_records.origin_uri"),
    member("fetched_at", "evidence.evidence_records.fetched_at", INSTANT),
    member("locator_kind", "evidence.evidence_records.locator_kind"),
    member("locator", "evidence.evidence_records.locator"),
    optional("excerpt_sha256", "evidence.evidence_records.excerpt", DIGEST),
    optional("excerpt_rights", "evidence.evidence_records.excerpt_rights"),
    member("rights", "evidence.evidence_records.rights"),
    member("code_sha256", "evidence.evidence_records.code_digest", DIGEST),
    member("contract_sha256", "evidence.evidence_records.contract_digest", DIGEST),
    optional("curator", "evidence.evidence_records.curator"),
    optional("cited_source", "evidence.evidence_records.cited_source_id"),
)
CLAIM: Final = (
    member("subject", "evidence.claims.kn_id", KN_ID),
    member("field", "evidence.claims.field_id"),
    optional("set_item", "evidence.claims.source_item_key", key("setitem")),
    member("conditions_sha256", "evidence.claims.conditions_json", DIGEST),
    member("record", "evidence.claims.record_id", key("srcrecord")),
    member("source_version", "evidence.claims.source_version_id", DIGEST),
    optional("change_set", "evidence.claims.change_set_id", DIGEST),
    member("change_kind", "evidence.claims.change_kind"),
    optional("supersedes", "evidence.claims.supersedes", key("claim")),
    optional("revision_kind", "evidence.claims.revision_kind"),
    optional("decision_ref", "evidence.claims.decision_ref"),
    member("evidence", "evidence.claims.evidence_id", key("evidence")),
    optional("original_value_sha256", "evidence.claims.original_value", DIGEST),
    optional("original_unit", "evidence.claims.original_unit"),
    optional("value_text_sha256", "evidence.claims.value_text", DIGEST),
    optional("value_language", "evidence.claims.value_language"),
    optional("value_number", "evidence.claims.value_number", NUMBER),
    optional("value_boolean", "evidence.claims.value_boolean", FLAG),
    optional("value_date", "evidence.claims.value_date"),
    optional("value_concept", "evidence.claims.value_concept"),
    optional("value_object", "evidence.claims.value_kn_id", KN_ID),
    optional("missing_reason", "evidence.claims.missing_reason"),
    optional("normalized_unit", "evidence.claims.normalized_unit"),
    optional("conversion_rule", "evidence.claims.conversion_rule"),
    member("assertion_type", "evidence.claims.assertion_type"),
    member("evidence_class", "evidence.claims.evidence_class"),
    optional("confidence", "evidence.claims.extraction_confidence", NUMBER),
    optional("source_label", "evidence.claims.source_verification_label"),
    *_period("claims", "event", "published", "valid_from", "valid_to"),
    member("observed_at", "evidence.claims.observed_at", INSTANT),
)
FACT_VERSION: Final = (
    member("fact", "evidence.canonical_facts.fact_key", key("fact")),
    optional("claim", "evidence.canonical_facts.claim_key", key("claim")),
    optional("unresolved_reason", "evidence.canonical_facts.unresolved_reason"),
    member("mode", "evidence.canonical_facts.mode"),
    member("policy_sha256", "evidence.canonical_facts.policy_digest", DIGEST),
    member("outcome", "evidence.canonical_facts.outcome"),
    member("criterion", "evidence.canonical_facts.deciding_criterion"),
    member("winner_sha256", "evidence.canonical_facts.winner_criteria_json", DIGEST),
    optional("runner_up_sha256", "evidence.canonical_facts.runner_up_criteria_json", DIGEST),
    member("verification", "evidence.canonical_facts.verification_state"),
    member("owner_override", "evidence.canonical_facts.owner_override", FLAG),
    optional("review_item", "evidence.canonical_facts.review_item_id", key("reviewitem")),
    *_period("canonical_facts", "valid_from", "valid_to"),
    member("knowledge_from", "evidence.canonical_facts.knowledge_from", INSTANT),
)


def _recipe(
    code: int,
    label: str,
    table: str,
    meaning: str,
    members: tuple[Member, ...],
    daily: Daily | None = None,
) -> Recipe:
    return Recipe(code, label, meaning, members, daily, f"{_CONTRACT}/{table}")


KINDS: Final = (
    _recipe(
        0x210,
        "evidence",
        "evidence_records",
        "One located passage of one fetched source, read by one version of the code.",
        EVIDENCE,
        Daily("fetched_at", "capture time of the archived or staged fetch"),
    ),
    _recipe(
        0x211,
        "claim",
        "claims",
        "One statement of a source record version about one field of one object.",
        CLAIM,
        Daily("observed_at", "capture time of the statement"),
    ),
    _recipe(
        0x212,
        "confirmation",
        "claim_confirmations",
        "One later observation of an unchanged claim.",
        (
            member("claim", "evidence.claim_confirmations.claim_key", key("claim")),
            member("source_version", "evidence.claim_confirmations.source_version_id", DIGEST),
            member("fetch", "evidence.claim_confirmations.fetch_id", FETCH),
        ),
    ),
    _recipe(
        0x213,
        "alias",
        "aliases",
        "One alias text of an object that a claim states.",
        (
            member("subject", "evidence.aliases.kn_id", KN_ID),
            member("alias", "evidence.aliases.alias"),
            member("language", "evidence.aliases.language"),
            member("normalized", "evidence.aliases.normalized_key"),
            member("normalizer", "evidence.aliases.normalizer"),
            member("claim", "evidence.aliases.claim_key", key("claim")),
        ),
    ),
    _recipe(
        0x214,
        "translation",
        "text_translations",
        "One derived translation of a text claim.",
        (
            member("claim", "evidence.text_translations.claim_key", key("claim")),
            member("language", "evidence.text_translations.language"),
            member("text_sha256", "evidence.text_translations.text", DIGEST),
            member("method", "evidence.text_translations.method"),
            member("provenance", "evidence.text_translations.provenance"),
        ),
    ),
    _recipe(
        0x215,
        "relation",
        "relation_assertions",
        "One typed relation between two objects under its qualifiers and validity.",
        (
            member("subject", "evidence.relation_assertions.subject_kn_id", KN_ID),
            member("type", "evidence.relation_assertions.relation_type"),
            member("object", "evidence.relation_assertions.object_kn_id", KN_ID),
            member("qualifiers_sha256", "evidence.relation_assertions.qualifiers_json", DIGEST),
            *_period("relation_assertions", "valid_from", "valid_to"),
        ),
    ),
    _recipe(
        0x216,
        "assertion",
        "relation_assertions",
        "One opening of a relation by a claim.",
        (
            member("relation", "evidence.relation_assertions.relation_key", key("relation")),
            member("opened_by", "evidence.relation_assertions.opened_by", key("claim")),
        ),
    ),
    _recipe(
        0x217,
        "fact",
        "canonical_facts",
        "One field of one object under one condition set for one audience.",
        (
            member("subject", "evidence.canonical_facts.kn_id", KN_ID),
            member("field", "evidence.canonical_facts.field_id"),
            member("conditions_sha256", "evidence.canonical_facts.conditions_json", DIGEST),
            member("audience", "evidence.canonical_facts.audience"),
        ),
    ),
    _recipe(
        0x218,
        "factversion",
        "canonical_facts",
        "One knowledge-time version of a fact's selection.",
        FACT_VERSION,
    ),
    _recipe(
        0x219,
        "outcome",
        "selection_outcomes",
        "Why one claim filled, replaced, supported or contested a fact version.",
        (
            member("version", "evidence.selection_outcomes.fact_version_id", key("factversion")),
            member("claim", "evidence.selection_outcomes.claim_key", key("claim")),
            member("outcome", "evidence.selection_outcomes.outcome"),
            member("criterion", "evidence.selection_outcomes.criterion"),
            member("criteria_sha256", "evidence.selection_outcomes.criteria_json", DIGEST),
        ),
    ),
    _recipe(
        0x21A,
        "reviewitem",
        "review_items",
        "One question for a reviewer, by its subject and candidates.",
        (
            member("item_kind", "evidence.review_items.kind"),
            optional("subject", "evidence.review_items.kn_id", KN_ID),
            optional("field", "evidence.review_items.field_id"),
            optional("fact", "evidence.review_items.fact_key", key("fact")),
            # A digest, because one tied field of a large source can have thousands of candidates.
            member("candidates_sha256", "evidence.review_items.candidates_json", DIGEST),
            member("reason", "evidence.review_items.reason_code"),
        ),
    ),
)
