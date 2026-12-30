# Keys and Identity Roles

Every key, digest and identifier column of a registered contract states what it identifies. The
[identifier design](../../../design/identifiers.md) is normative; this page describes what the code
does now. Every registered contract stores a key as a native `uuid` and a digest as 32 bytes. KN's
code, exports, journals and commands use the text forms.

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

A long source text enters a recipe by its SHA-256 (`excerpt_sha256`, `original_value_sha256`,
`value_text_sha256`, `text_sha256`, `raw_value_sha256`, `message_text_sha256`), because kn-ontology
limits a canonical input to 65,536 bytes.

`kn.contracts.row_keys.row_key` derives the key of a row from its columns by the recipe of the kind,
so one rule serves evidence, supply and domain rows. A producer without a table row, such as a
staged book fetch, calls `kn.keys.registry.derive`.

## Text forms at each boundary

`kn.keys.typed` names the text form of each reference that a model holds. A value of another form, such
as a 64-hex key, is a `KeyFormError` with code `key.form`. Its message names the accepted forms and never
repeats the value. No code reads, maps or translates a 64-hex key.

| Boundary | Refusal |
| --- | --- |
| Decision, identity and exchange journals | `KeyFormError` when the journal is read; the file is unchanged |
| Interchange package | A diagnostic with rule `key.form` at the claim key |
| Review and identity commands | `E_KEY_FORM` with a hint |
| A statement that binds a value | `KeyFormError` before PostgreSQL runs it (`kn.contracts.key_storage`) |
| PostgreSQL | The generated check of the column |

`make db-rebuild` and `kn db verify` compare the digest of the key registry with
`system.installed_contracts.key_registry_digest`. A rebuild under another registry snapshot is refused
with `E_KEY_REGISTRY` before it changes a row, because it would replace every key that journals and
packages cite. `make db-reset` starts a new development database.

A key has two limits. A kind whose key starts with a day accepts 1970-01-01 to 2149-06-06, and a
canonical input has at most 65,536 bytes. Outside data that breaks a limit is refused before anything
that a rebuild reads again is stored, because the derivation would then stop every rebuild:

| Input | Refusal |
| --- | --- |
| Interchange package | A diagnostic with rule `key.day` or `key.size` |
| Book package | `member_shape` with the member that holds the capture time or the row ID |
| Row of a curated file | Quarantine as `citation_invalid` for the capture time |
| Record of a mapped source | Quarantine as `value_invalid` for a native key, locator, unit or language that is too long |
| Review decision | A request ID that is too long is refused before the journal |

`fits_key` in `src/kn/keys/registry.py` is the size rule for outside text. A member that can grow with
the data enters its key as a digest: a review item can name any number of candidates. A new producer
applies `fits_key` to each outside text that a recipe holds as text.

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
partial dates and geometries need none. URIs, units, prices and classification codes are values.
Lint cannot find an identifier that neither its name nor its description shows, so such a column is
declared by review. `tests/integration/undeclared_keys.py` looks at the stored values instead: after
the integrated baseline, the InvenTree import and an exchange, no column without a role holds a key,
a KN ID or a SHA-256. Its two exceptions name their reason.

A `uuid` column holds a key or an ID and never a digest, so lint refuses a description that calls
one a SHA-256. The description reaches the documents and the models of every engine.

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
as a JSON value. A queue choice checks its candidates by the kind of its item. A fetch reference in an
identity event is an archive fetch ID or a `stagedfetch` key, and an archive record ID is always an
archive ID.

## Generated native forms

ODCS `physicalType` selects the native form of a column, and every key and digest column of a
registered contract sets it. For a native column the compiler generates:

- `uuid` or `bytea`, and a check named `ck_<table>_<field>_key`. It reads the kind code, version and
  variant from the bytes of the value. PostgreSQL's `uuid_extract_version` is null for another variant,
  and a null check passes, so the check never uses it. A required column needs a true result; an
  optional column also accepts NULL.
- A non-deferrable `uq_<table>_<field>` constraint for a derived key beside the primary key, so
  `ON CONFLICT` can name it. A complete unique index serves instead; a partial one does not.
- One JSON Schema alternative and one Pydantic pattern for each accepted kind, a named Avro `fixed` in
  namespace `kn.key`, and an Elasticsearch `keyword`.

A unique index over a column that can be null can declare `nullsNotDistinct`. The active subject of an
exchange binding uses it, because a parameter template has no KN ID.

## Derivation inventory

`src/kn/contracts/resources/keys/derivations.json` lists each function that hashes, with one entry
per hash that states its role. A hash is never a key, so the check refuses an entry with a key role.
`make contract-check` compares the inventory with the code. It refuses a new hash, a stale entry, a
shortened digest without an entry, and a 64-hex or key pattern outside `kn.keys`. The check follows
imports and aliases of `hashlib`, `hmac`, `uuid` and KN's own digest functions, and it sees a slice
of a value whose name says that it is a digest. It does not follow a hash that another library
computes, and a call to any other KN function counts only where that function hashes.

No producer writes the 13 observation tables of the space model yet, so their kinds have recipes and
vectors only.
