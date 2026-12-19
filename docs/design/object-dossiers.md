# Object dossier method

The [capability](spec.md#object-dossiers) shows the same facts for every object of interest in an
entity class. A satellite system, a terminal model, an operator or a chip family each get one
reviewed profile instead of a bespoke page. The engine is domain-agnostic. The
[space system profile](domains/space.md#system-dossier) is its first use, and the terminal-model
profile is the second real class.

## Watch lists

A watch list is a reviewed file at `domains/<domain>/dossiers/<entity-class>-watchlist.yaml`. It
names each object of interest by KN ID or by a qualified identifier that resolves to one, with an
optional reason and owner. An identifier that matches no object or more than one object is
reported, never guessed. Membership changes are reviewed like any other input file. A watch list
selects objects; it never creates or merges identities. Objects without a KN ID are resolved
through reviewed identity decisions in the domain journal, and the dossier reports resolution
coverage per watched object.

## Dossier profiles

A dossier profile is a reviewed file at `domains/<domain>/dossiers/<entity-class>.yaml`. It
declares:

- the entity class and the registered contracts it reads;
- sections in display order, each with a title message key for both locales;
- **fields**: a registered field ID or a relation path, the display unit, and whether the field is
  additive across a group;
- **series**: an observation table, its condition keys and the time axis, such as launches per
  year;
- **matrices**: a row field, a column field and a cell value, all registered, and an aggregation
  rule such as the strongest status;
- **milestones**: the event fields that feed a dated timeline;
- **context series**: a global series shown on every dossier of the class, such as the space
  weather scales, keyed by observation and never by object;
- the change window for the change log, such as 30 days;
- the empty-state label for each field: `not loaded` when no approved source covers it, and
  `restricted` when evidence exists but is not permitted for the audience.

Profiles only select and display registered fields. They never derive a value. A derived column,
such as the IEEE band of a frequency assignment, is a reviewed derived field with lineage in the
owning domain. Validation rejects unknown field IDs and relations, a sum over a field marked
non-additive, and a matrix whose fields could place one value in two cells.

## Projection

A profile compiler turns each profile into one SQL projection. Its rows are typed: numeric value,
text value, unit, value kind, missing reason and rights class. Each row is keyed by object, field,
dimension keys (such as a matrix row and column or a market) and an observation key (such as a
series point or milestone), and carries a validity interval rather than a per-date snapshot. The
change log matches rows across revisions by those keys.

- `kn dossier show <class> <object> [--as-of DATE]` queries the projection and prints one
  dossier in the terminal or as Markdown under `$DATA_DIR/dossiers/<run-id>/`.
- `kn dossier changes <class> <object>` lists keyed changes inside the profile's change window.
- dbt materializes the same SQL into analytics marts. One Superset template keyed by entity class
  and object ID reads them in both locales, using native filters and URL-parameter drill-through
  with no dependency on Jinja templating.
- Every shown value explains through `kn lineage` and "Why this fact?".

Because the CLI and the dashboard read one projection, they show the same values and labels for
the same as-of date; an acceptance check compares them. A value derived from any restricted
operand inherits the most restrictive rights class. Owner-private values show as `restricted` in
every bundle and appear only in CLI output. The dossier page is part of the operations performance
gate, and the projection indexes object, field and validity start.

From a dossier, an analyst can open the [topic investigations](topic-investigations.md) that cite
the object, the know-how that applies to it and the evidence behind each value.
