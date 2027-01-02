"""Loader policy. New tables are append-only unless a writer needs to change stored rows."""

from kn.domains.space.schema import table_names

READ = ("SELECT",)
APPEND = (*READ, "INSERT")
SEQUENCE = ("USAGE", "SELECT")
MARKERS = {"system.installed_contracts", "system.alembic_version"}

# Only upserts and explicit updates require UPDATE. Replacing an entire projection during
# an administrative rebuild does not justify DELETE in an ordinary session.
_UPDATES = {
    "system": {"source_catalogue", "source_run_attempts", "source_http_requests"},
    "identity": {
        "objects",
        "object_classes",
        "source_records",
        "identifiers",
        "attributes",
        "links",
        "projection_checkpoint",
    },
    "evidence": {"claim_evidence_status", "canonical_facts"},
    "semantic": {
        "namespaces",
        "namespace_labels",
        "terms",
        "labels",
        "alternative_labels",
        "concept_schemes",
        "concepts",
        "concept_mappings",
        "entity_tags",
    },
    "supply": {
        "organizations",
        "organization_roles",
        "organization_brands",
        "organization_aliases",
        "organization_tax_ids",
        "product_families",
        "product_models",
        "manufacturer_parts",
        "part_aliases",
        "orderable_variants",
        "supplier_offers",
        "document_references",
    },
}
_DELETES = {
    "identity": {"redirects"},
    "evidence": {"canonical_facts", "selection_outcomes", "review_items"},
    "semantic": {"entity_tags", "concept_mappings", "labels", "terms"},
    # The writer replaces a row with the claims or facts that it shows. The snapshot tables of other
    # contracts in this schema stay append-only.
    "space": set(table_names()),
}


def table_rights(schema: str, name: str) -> tuple[str, ...]:
    if f"{schema}.{name}" in MARKERS:
        return READ
    rights: tuple[str, ...] = APPEND
    if name in _UPDATES.get(schema, set()):
        rights += ("UPDATE",)
    if name in _DELETES.get(schema, set()):
        rights += ("DELETE",)
    return rights
