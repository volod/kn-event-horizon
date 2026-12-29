# Identity Contracts

The editable ODCS source is
[`src/kn/contracts/resources/identity/1.0.0.json`](../../../src/kn/contracts/resources/identity/1.0.0.json).
Its local reference catalog defines exact source-anchor comparison. Class profiles use the
[profile schema](match-profile.schema.json) and the semantic validation in
`kn.identity.profiles.Profile`. Load a reviewed profile by class.

| Entity class | Profile |
| --- | --- |
| `core.organization` | [Organization](match-profiles/organization.json) |
| `core.product_family` | [Product family](match-profiles/product_family.json) |
| `core.product_model` | [Product model](match-profiles/product_model.json) |
| `core.manufacturer_part` | [Manufacturer part](match-profiles/manufacturer_part.json) |
| `core.orderable_variant` | [Orderable variant](match-profiles/orderable_variant.json) |
| `core.supplier_offer` | [Supplier offer](match-profiles/supplier_offer.json) |
| `core.document_reference` | [Document reference](match-profiles/document_reference.json) |

The [supply storage contract](../supply/supply.odcs.json) declares each class's profile in its
`kn.identity` table metadata. The profiles ship uncalibrated. Keep the exact version and digest of profiles used for durable
records so the comparator results and probabilities can be reproduced. A calibrated revision
requires a held-out evaluation reference. `kn identity calibrate` writes that report under
`$DATA_DIR/identity-eval/<run-id>/` and does not edit the profile files.

The [event schema](event.schema.json) is generated from `kn.identity.events.Event`. Every JSON
Lines entry carries its sequence, predecessor digest, event digest, UTC instant, actor, reason,
evidence, optional decision reference and discriminated payload. A match event also records the
profile digest and version, candidates, comparator evidence, weights, score, probability and
decision. Every match carries a trace with the request digest, source version, route, prior,
expected follow-up count and minted ID if applicable. A review match also carries its
observation and profile. Every attribute event names its contributing source record, so matching
keeps one view of evidence per record. Tests compare both schemas with their Python models.

Partial-update tracking appends a version and its change set, or a `record_seen` sighting of an
already recorded version in a later fetch. Each field change's hashes must agree with its class:
`added` has only a current hash, `changed` and `emptied` have two different hashes, `unchanged`
has two equal hashes, `removed` has only a previous hash, `not_stated` has no current hash, and
`outdated` has only the current hash of its field. An `added` or `changed` value of a late version can
name the newer version that leaves it empty in `emptied_by`. `compared_with` names the version whose
claim a late change repeats or comes before, when that is not the latest one. A hash carries
`scheduled` when the reading is a change that its source schedules. A version records its empty scalars and
all its sets in `blanks`, with the evidence that a claim about them cites.
A set field hash includes a sorted `items` list of member keys and their reading hashes. An
explicit empty list records a stated empty set. Changes for individual members carry `item_key`.
Replay matches current hashes to the version's field or member hashes and requires every stated
member to be accounted for. Earlier v1 versions and changes omit both set properties and keep
their hashes.

Every merge, split, reclassification and restoration cites a review decision.

The storage contract declares `kn.identity` on objects and source records and the shared
`kn.humanVerification` trait on every dataset. Decision references and imported verification text
grant no human verification stamp. See the [available registry and replay
interfaces](../../../docs/impl/current/object-identity.md) for trust and transaction boundaries.
