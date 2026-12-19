# InvenTree category and tag import

## Work contract

```markdown
#### inventree-category-tag-import

The owner's part categories and tags say how the owner classifies parts, and an import drops them.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The [read import](current/inventree-exchange.md#read-import), and concept schemes,
  concept mappings with analyst crosswalks, and entity tags of
  [Ontology and taxonomy](current/ontology-taxonomy.md). Finding IEA-20 of the
  [adapter audit](records/0113-inventree-exchange-inventree-exchange-implementation-audit.md).
- User-visible outcome: An import reads the instance's part categories as concepts of a `native`
  scheme of that instance, with their parents, and the tags of parts and supplier parts as entity
  tags. A reviewed analyst crosswalk maps a native category to a concept of a KN classification
  scheme, and only then do its parts carry that concept.
- Scope boundary: Read only. No category or tag is written to InvenTree, and no crosswalk is made
  automatically.
- Data and artifact paths: `interchange/inventree/profiles/api-570.yaml`,
  `src/kn/interchange/inventree/imports/`, `tests/interchange/inventree/`, `tests/integration/`,
  and the task record.
- Execution path: Import the seed catalogue's categories and a tagged part, add one reviewed
  crosswalk, rebuild, and replay without network.
- Acceptance gates: The categories become the same native concepts on every run. A crosswalked
  category classifies its parts in the KN scheme, and an unmapped one does not. Tags become
  entity tags. A replay reproduces both. The adapter profile no longer lists categories and tags
  as unmapped.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing: 130 tasks, agent 109, human 21, agent
tasks with human prerequisites 75. Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12,
RUN NEEDED 11. Stages: DELIVERY 123, MODEL 7. Priority agent task `inventree-category-tag-import`.
Priority human task `provide-supply-source-access`.

Categories and tags have no interchange field. The adapter profile names them as `semantic`
reads. Part and supplier-part lists and lookups send `tags=true`, because InvenTree 1.7.6 omits
`tags` unless that parameter is set. The part list schema does not declare the `tags` field, so
the field stays out of the list operation. The supplier-part list schema declares neither the
field nor the boolean `tags` filter; the live API still returns the names with `tags=true`.

Native concept codes are the InvenTree primary keys. Namespace codes replace hyphens in the
instance ID with underscores, because a namespace code cannot contain a hyphen. A repeated
category name uses the path string, and a repeated tag name uses the slug. A vanished category
or tag stays as a deprecated concept.

Reviewed crosswalks live in `interchange/inventree/crosswalks.yaml`. Reviewed seeds load before
native concepts exist, so the import loads the file after those concepts are written. The
committed file has no row. An import never infers a mapping from a name. Classification tags
use method `reviewed analyst crosswalk`. Native tags use method `InvenTree tag` and verification
`unreviewed`. An internal part stands for its manufacturer part, so its tags become entity tags
of that manufacturer part. Supplier-part tags become entity tags of the offer.

The content token includes the semantic fields and the reviewed crosswalks of the instance.
A rebuild writes the native schemes again, because reviewed seeds cannot hold them. Seed
mappings cite publication evidence IDs that are not `evidence_records` rows, so classification
validation keeps those cited IDs.

The seed catalogue now tags part `KN-SEED-0001` with `KN-SEED-EVAL` and supplier part
`SSX-0001` with `KN-SEED-OFFER`. `make inventree-test-seed` applies those tags.

## Acceptance evidence

The seeded test stack answered as InvenTree 1.7.6 (API 570). Part `KN-SEED-0001` listed category
3 and tag `KN-SEED-EVAL` with `tags=true`. Supplier part `SSX-0001` listed tag `KN-SEED-OFFER`.
The tag list held those two names. Categories were `KN Seed`, `Passives`, `Resistors`,
`Capacitors` and `Semiconductors`, with path `KN Seed/Passives/Resistors`.

| Gate | Result |
| --- | --- |
| Categories become the same native concepts on every run | Scripted and live imports wrote `microelectronics.inventree_inventree_test_categories.3` labelled `Resistors`, parent `...categories.2`. A rebuild reproduced the labels |
| A crosswalked category classifies its parts, and an unmapped one does not | With reviewed row `KN Seed/Passives/Resistors` -> `microelectronics.product_v1.X`, only part `1` carried that concept. Capacitor part `2` did not. Without a row, no part carried it |
| Tags become entity tags | Part `1` carried native tag concept `...tags.1`. Offer `1` carried `...tags.2` |
| A replay reproduces both | Offline rebuild after the crosswalk reproduced the same entity-tag IDs, entities and concepts |
| The adapter profile no longer lists categories and tags as unmapped | `kn inventree profile` reported `api-570` valid. The import report omitted `category` and `tags` from unmapped part fields, and omitted category and tag names from unmapped semantic fields |
| `uv run pytest tests/interchange/inventree/test_native.py tests/interchange/inventree/test_adapter_profile.py tests/interchange/inventree/test_seed.py tests/interchange/inventree/test_import_reading.py tests/interchange/inventree/test_import_rules.py` | passed |
| InvenTree integration tests, including `tests/integration/test_inventree_categories.py` | 35 passed |
| `make test-inventree` | 25 passed |
| Live YAML crosswalk rebuild of the seeded stack | classified only the resistor part |
| `make inventree-test-seed` | tags present; catalogue counts unchanged |
| `make ci` | 2539 passed |

The live first import used 33 requests and 130 claims, the same counts as before this change.
A second live run was `not_modified` with 12 requests.

Status: accepted.

## Handoff

Before: 130 tasks, agent 109, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 11. Stages: DELIVERY 123, MODEL 7.
Priority agent task `inventree-category-tag-import`. Priority human task
`provide-supply-source-access`.

After: 129 tasks, agent 108, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 97, HUMAN-GATED 12, RUN NEEDED 11. Stages: DELIVERY 122, MODEL 7.
Priority agent task `counterpart-acceptance-implementation-audit`. Priority human task
`provide-supply-source-access`.

`inventree-exchange` stays `planned` until the group audit. The counterpart-acceptance audit
now cites this record and has no remaining `Requires` entry. Reviewed crosswalks stay empty
until a person adds a row. No commit or push was made.
