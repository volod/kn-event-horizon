# Keys and Identity Roles

Every key, digest and identifier column of a registered contract states what it identifies. The
[identifier design](../../../design/identifiers.md) is normative; this page describes what the code
does now. Producers still write SHA-256 text keys. `compact-key-adoption` in the [plan](../../plan.md)
switches them to the native forms below.

## Key registry

kn-ontology `3.1.0` is a runtime dependency and owns every canonical form, derivation and key pattern.
`kn.keys.registry` builds KN's key space from three parts:

- kn-ontology's core kinds;
- the manifest that book-ocr publishes, vendored as
  `src/kn/contracts/resources/keys/book-ocr-3.1.0.json` and read only by its pinned digest
  `KEY_REGISTRY_SHA256`. The runtime never imports book-ocr;
- KN's 53 kinds in the range `0x200` to `0x3FF`, from the recipes in `src/kn/keys/kinds/`.

The merged registry must have the pinned digest `KN_REGISTRY_SHA256`. Building the key space replays
the vectors of `kn-vectors.json` for every KN kind, once per process. A changed recipe therefore needs
a new kind and a reviewed pin.

A recipe names each member, its `kn.fieldId`, its type and whether it is required. The columns of a
table never decide a key, so a new descriptive column changes none. Members that no contract stores,
such as the request ID of a decision client, are listed with their meaning in `LOGICAL_FIELDS`. A
fetch reference is a union of kn-ontology's `archive` type and a staged book fetch, so an archive ID
in upper case is refused as `type.union`.

Loading the reviewed deployment set checks each recipe against the contracts
(`kn.contracts.key_bindings`). Each member must name one stored or logical field of its table, with the
same presence and with a type, role and kind that can hold it. The table of a kind must hold its key.

## Declared roles

`kn.key` gives a string column one role, and kinds where the role needs them:

| Role | Kinds | Native type | Column needs a foreign key |
| --- | --- | --- | --- |
| `content_key`, `operation_key` | required | `uuid` | unless it is the table's own key |
| `opaque_id` | none | `uuid` | unless it is the table's own key |
| `archive_identity` | only for a fetch reference | `uuid` | always a reference |
| `event_identity`, `hash_link` | none | `bytea` | unless it is the table's own event |
| `version_digest`, `integrity_digest`, `identity_digest` | none | `bytea` | no |
| `logical_id`, `native_id` | none | text | no |

`kn contract lint` names a column without a role when the column belongs to a primary, foreign or
unique key, has a `physicalType`, or has a name or description that says it holds a key, a digest or
an identifier. The names include part numbers, cited evidence, people and namespaces. Value lists,
partial dates and geometries need none. URIs, units, prices and classification codes are values. Lint
cannot find an identifier that neither its name nor its description shows, so such a column is declared
by review.

A reference without a foreign key states why in `unlinked`:

| Reason | Target |
| --- | --- |
| `other_contract` | A row of another registered contract; SQL foreign keys stay within one contract |
| `projection` | An object that the engine checks before it projects the row |
| `raw_archive` | A record of the raw archive or a staged package |
| `other_producer` | A record that another producer or another ledger row may own |
| `retained` | A row that KN may delete while it keeps the key |
| `versioned` | A fact, which has several rows, so its key is not unique |
| `unstored` | A value that no table holds, such as a source set item |

A foreign key accepts only the role, kinds and physical type that its target holds. A second column of
a table's own kind is a reference, so it needs a foreign key as well. `repeats` marks a derived key
that several rows share, such as the fact key of its versions.

A JSON column lists the keys inside it in `kn.nestedKeys`, by JSON path, role and kinds, under the
same rules for kinds as `kn.key`. The empty path is the whole document. An empty list states that KN
writes no key there; a copied source cell can still hold an identifier of its source. A path can
have several entries when it holds several forms. The target of a decision names a row of any
reviewable dataset, so its key accepts every kind that such a dataset has. An exchange value holds a
KN ID when its field is a reference, such as `part.manufacturer`. The `evidence` of a decision or an
identity event is text that its writer cites, and it can be an archive record ID.

A test walks each decision and identity event model and fails for a text path that is neither
declared nor on its reviewed list of prose. A compared, original or normalized attribute value is a
KN ID when the attribute is a reference, so those paths declare one. The columns
`identity.attributes.original` and `identity.attributes.normalized` hold values of any attribute and
state no role.

A match that needs review also keeps the observation and the profile as whole JSON texts,
`review_observation` and `review_profile`. No path reaches into them. The observation holds the
source key and the version, which can be a fetch ID, and it can name KN IDs. Its own model reads it
when the decision is accepted.

The typed models that write these documents check the values: review
candidates, decision events and identity events accept only their declared digest or KN ID form. The
candidates of a queue choice, the key of a decision target and an exchange value are typed as text or
as a JSON value. Archive and
fetch IDs in identity events are still plain text, because producers write other forms.

## Generated native forms

ODCS `physicalType` selects the native form of a column. No registered contract sets it yet, so the
generated SQL, JSON Schema and models of the registered contracts did not change. For a native column
the compiler generates:

- `uuid` or `bytea`, and a check named `ck_<table>_<field>_key`. It reads the kind code, version and
  variant from the bytes of the value. PostgreSQL's `uuid_extract_version` is null for another variant,
  and a null check passes, so the check never uses it. A required column needs a true result; an
  optional column also accepts NULL.
- A non-deferrable `uq_<table>_<field>` constraint for a derived key beside the primary key, so
  `ON CONFLICT` can name it. A complete unique index serves instead; a partial one does not.
- One JSON Schema alternative and one Pydantic pattern for each accepted kind, a named Avro `fixed` in
  namespace `kn.key`, and an Elasticsearch `keyword`.

## Derivation inventory

`src/kn/contracts/resources/keys/derivations.json` lists each function that hashes, with one entry per
hash: its role, and the intended kinds when the result is a key. Every key entry is a transitional
allowance that adoption removes. `make contract-check` compares the inventory with the code. It refuses
a new hash, a stale entry, a shortened digest without an entry, and a 64-hex or key pattern outside
`kn.keys`. The check follows imports and aliases of `hashlib`, `hmac`, `uuid` and KN's own digest
functions, and it sees a slice of a value whose name says that it is a digest. It does not follow a hash
that another library computes, and a call to any other KN function counts only where that function hashes.

A staged book fetch and the source of a scan are cited by name today, without a hash, so no entry names
the kinds `stagedfetch` and `booksource`. No producer writes the 13 observation tables of the space
model.
