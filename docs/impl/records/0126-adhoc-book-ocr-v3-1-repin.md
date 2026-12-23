# book-ocr 3.1.0 Re-pin

## Work contract

Direct request (2026-12-22). Pin [book-ocr `v3.1.0`](https://github.com/volod/book-ocr/releases/tag/v3.1.0),
in which the owner fixed the kn-ontology and book-ocr findings of
[record 0125](0125-adhoc-book-ocr-v3-repin.md). Replace the string workaround for archive IDs in key
recipes with kn-ontology's `archive` type.

## Implementation and decisions

- `pyproject.toml` and `uv.lock` pin book-ocr at tag `v3.1.0` (`9778c6b`), which brings kn-ontology
  `v3.1.0` (`0366c34`). No other package changes.
- The string workaround was a rule of the [identifier design](../../design/identifiers.md#kn-kinds-and-recipes)
  and of `compact-key-contract`; no KN code implemented it. Both now use
  `Value(type="archive", prefix="urn:uuid:")` in the fetch reference union, and KN's own form check
  before derivation is dropped. `compact-key-contract` still writes the recipes.
- No pin in `kn.books.contract` changes. The file keeps its bytes, because the importer digest
  hashes them and a changed digest archives every book again.

| Finding of record 0125 | Release | Effect on KN |
| --- | --- | --- |
| BO3-01, `key_pattern` covers core kinds only | Fixed in kn-ontology `3.1.0`: `key_pattern(..., registry=...)` | `compact-key-contract` takes its patterns from it |
| BO3-02, no recipe type for an archive UUIDv5 | Fixed in kn-ontology `3.1.0`: the `archive` type | The string workaround is removed |
| BO3-03, no published registry manifest | Fixed in book-ocr `3.1.0`: `registry/key-registry.json` | `compact-key-contract` keeps a reviewed copy of that file |
| BO3-04, documentation promises a migration tool | Fixed in kn-ontology `3.1.0` | None |

## Acceptance evidence

Status: accepted on 2026-12-22.

| Check | Result |
| --- | --- |
| Lock change | Only book-ocr and kn-ontology move |
| Pins against the installed release, `tests/books/test_release_pins.py` | Passed with no pin changed: twelve contract digests, the registry digest, and the three key formats |
| Published `registry/key-registry.json` at the tag | Its SHA-256 is `KEY_REGISTRY_SHA256`, and `Registry.read` accepts it |
| Prototype registry over that file: a staged-fetch kind and a kind with the fetch reference union | Verifies as a superset of the book snapshot and declares schema `1.1.0` |
| `archive` type with an ID from `kn.archive.model.stable_id` | Derives a key; the staged alternative derives another |
| `archive` type with other input | Eight forms refused as `type.union`: two in upper case, no prefix, UUIDv4, UUIDv7, a non-RFC variant, a trailing newline, and a staged-fetch key |
| `key_pattern("book", registry=...)` over the merged registry | Equals `DOCUMENT_KEY` |
| `make ci-checks` and `make test`, the two parts of `make ci`, run in parallel | Passed; 2,603 unit tests |
| Database and heavy tests of the modules that use the fixture package | 9 passed: archived import, replay, rebuild, and export rights |

The rest of the `integration or heavy` suite was not run, because only those modules read the two
packages. The whole recovered book was not imported again: book-ocr's release record verifies its
`3.0.0` package with `3.1.0`, and no KN code changed. The prototype was a temporary script;
`compact-key-contract` adds the lasting tests with its recipes.

## Handoff

The plan keeps its tasks: 164 before and after (142 agent, 22 human). `compact-key-contract` still
requires only `exact-decimal-key-input`. The affected capabilities are `book-sources` and
`data-contracts`.
