# Object Identity

The identity storage contract, durable journal, deterministic replay with incremental writes,
reviewed lifecycle commands, profile-driven matcher, field-level partial-update tracking,
[match calibration](#match-calibration) and the [lineage lookup](#lineage-lookup) are available.
The first authorized calibration run left every class review-only; see
[record 0117](../records/0117-object-identity-identity-match-calibration.md) and the
[closed-research register](../future-research.md).

## Operator lifecycle commands

`kn identity show KN_ID` shows the requested object's [classes](#entity-classes) with their
evidence, its state, anchor, mint event, terminal successors, and current holdings.
`kn identity resolve KN_ID` returns the terminal IDs in sorted order, including multiple successors
after a split. An active or retired object without a successor resolves to itself.
`kn identity history KN_ID` returns events involving the object or its successor paths in journal
order, with their original actor, time, evidence and decision reference. These commands read the
durable identity journal, including any event pending SQL projection.

| Command | Operation |
| --- | --- |
| `identity merge KN_ID SURVIVOR` | Move current holdings and classes to a distinct active object without a [disjoint class](#entity-classes). |
| `identity split KN_ID SUCCESSOR SUCCESSOR ... --assign ITEM=KN_ID` | Assign every current link, identifier and attribute once. Repeat `--assign` with the holding's `event_id` from `show`. Use existing active successors. Each gets the classes that its links state. |
| `identity retire KN_ID` | Retire the object and close its current links. |
| `identity restore KN_ID` | Return a retired object without a successor to the active state. Closed links remain historical, and the next load links its records again. |
| `identity reclassify KN_ID [--add CLASS] [--end CLASS]` | Add an entity class, end one, or do both. The KN ID, links and claims stay. The last class of an object cannot end. |
| `identity calibrate [--samples PATH] [--run-id ID]` | Measure each class profile on held-out authorized samples and write `$DATA_DIR/identity-eval/<run-id>/`. |

Each mutation requires `--request-id`, `--performed-at` (an ISO 8601 instant with offset),
`--reason` and `--evidence` (a supporting reference). Review the displayed proposal on the
controlling terminal and enter `yes` to approve. The local Unix account supplies the reviewer
identity as `local:<account>`. The account must own `DATA_DIR` and the existing journal directories
and files, with group and other write permissions disabled. Give unattended workers separate
accounts that lack those permissions. The local protocol trusts the journal owner and processes with
equivalent access. Writes use the [loader login](runtime-platform.md#schemas-and-roles) on an
upgraded database.

`kn identity --data-dir PATH ACTION ...` overrides `DATA_DIR`; relative paths resolve from the
project root. When using a project's `.env`, load it with `scripts/shared/common.sh` and
`kn_load_env` before running the CLI. Help, headings, confirmations and diagnostics use English. Use
`--json` for structured output. Success for a mutation returns the full identity event and
`decision_id`. Input or transition errors report `E_INPUT`, a key of
[another form](data-contracts/keys.md#text-forms-at-each-boundary) reports `E_KEY_FORM`, terminal or
owner refusals report `E_IDENTITY_AUTH`, and SQL errors report `E_DATABASE`. While a source
adapter's interrupted match waits for its retry, a mutation reports `E_INPUT` before the
confirmation prompt and writes no review decision. Rerun the adapter first.

Merge and split preserve the original link ID and source record ID while changing link ownership.
Later claim lineage can follow that source record through the move. The original link and every move
remain in history.

A change also settles what depends on the objects, in its own transaction, as the
[effects table](../../design/spec.md#object-identity) promises. No rebuild or refresh is needed.
`kn.identity.store.apply` hands every projected event to `kn.review.settle`. It selects the facts of
the moved objects again, with the facts of other objects that name them, and moves their
[InvenTree bindings](inventree-exchange.md#identity-changes). An interrupted change leaves the old
data. The next identity write projects the pending event with all its effects. An identity write
projects only the review decisions of its pending events, not those of the whole history.

`tests/integration/test_identity_effects.py` compares each cell of the table with a rebuild, before
and after the next fetch states a name of both objects. It covers late claims, earlier decisions,
values that name a merged object, interruptions and a repeated request. It also checks that a merge
runs the same statements beside 60 unrelated objects as beside 10, and that no table gives it 50 more
live rows. The check gives the tables the statistics of large ones before each merge, so `ANALYZE` and
autovacuum do not change its result. A settled change names its facts and review items by key, at most
500 in one statement, because PostgreSQL can join a query inside a delete by a scan of the whole table.
`tests/integration/test_identity_bindings.py` does the same for bindings and InvenTree imports.

## Lineage lookup

`kn lineage REFERENCE [--field FIELD_ID] [--audience NAME] [--permit RIGHTS ...]` traces an object
or one field to every record and decision behind it. `REFERENCE` is a KN ID or a qualified
identifier `NAMESPACE:VALUE`, such as `inventree:vl-itree:part:42`; every colon is tried as the
separator, and an identifier held by more than one object, or by none, reports `E_INPUT`. A
reference without a colon can only be a malformed KN ID, so it reports `E_KEY_FORM`. The command
reads the identity journal, resolves the reference before it opens the database, and then reads the
evidence schema in a PostgreSQL read-only transaction. It also reads `$DATA_DIR/exchange/` for
outbound receipts. A missing exchange directory leaves that count at zero. It uses the
[reader login](runtime-platform.md#schemas-and-roles). An unavailable database reports `E_DATABASE`.
`--data-dir`, and `--json` behave as for `kn identity`. The text output gives English section
headings with counts followed by canonical JSON rows.

A lookup covers the reference's terminal successors and every object that redirects to them, so a
merged ID shows its survivor's lineage with the merge event, and a split ID shows both
successors. The view lists, in this order:

| Key | Content |
| --- | --- |
| `objects` | Class, state, anchor, mint event, successors and terminal IDs of each covered object |
| `history` | Mint, unlink, merge, split, reclassify, retire and restore events with actor, reason, evidence and decision reference |
| `identifiers`, `attributes`, `links` | Holdings of covered objects: the original `kn_id`, the current `owner`, the recording event and, for links, the record, method, score, match ID and closing event |
| `matches` | Match records for linked records or naming a covered object, with candidates, features, decision and trace |
| `records` | Linked and claimed source records with `last_seen` and every version: fetch ID, archive record ID, code digest, field hashes, change set and later sightings |
| `claims`, `confirmations`, `evidence` | Claims about covered objects in field and recording order, their confirmations, and the evidence rows both cite |
| `withdrawn` | Withdrawn claims about covered objects: claim key, KN ID, field, record, source version, archive record, recording and withdrawal time, and no content. Their rights went with the evidence, so a restricted audience gets only their number in `withheld` |
| `facts`, `outcomes`, `review_items`, `review_decisions` | Current fact versions of the audience, the selection outcome of each evaluated claim, and the review items and decisions the facts name |
| `receipts` | Outbound exchange receipts for covered objects, in time order: counterpart resource, interchange class, action, outcome, sync state, written value and read-back value |
| `withheld`, `gaps` | Counts of rows withheld by rights, and broken references in the chain |

A claim about a split object belongs to the successor that got its source record, so each
successor shows only the records and claims it received. `--field` keeps one stable field ID in
claims, facts, attributes, field hashes, change sets and outbound receipts. Versions that did
not state the field stay listed. JSON columns appear parsed, without their `_json` suffix, exact
decimals as plain strings and times in UTC.

The default audience is `internal`, and without `--permit` every rights statement is visible.
With `--permit`, a claim or confirmation whose evidence rights are not listed is withheld, and so
is every fact, outcome, review item or decision that would reveal it. A claim whose evidence row
is missing, or a fact naming a claim the view does not hold, is shown only to an audience that
permits every rights statement. An excerpt whose `excerpt_rights` are not permitted is removed
from evidence the audience may see. Identifiers, identity attributes and match features carry no
rights statement, so a restricted audience sees none of their values. `withheld` counts each kind of
withheld row and never shows its content. A restricted audience never receives book evidence, even
when `--permit` lists `local-only` or `redistributable`; only an export's
[reader audience](book-sources.md#export-exclusion) releases a book.

`gaps` reports `claim_record_missing`, `claim_version_missing` and `claim_change_set_missing` for a
visible claim the identity journal cannot place, `evidence_missing`, `fact_claim_missing`, and
`fact_subject_superseded` for a current fact stored under an object that was later merged or split.
For an audience that permits every rights statement, `claim_successor_missing` names a claim about a
split object whose record or recorded parent link cannot place it under a successor. A fragment
version's `parent_link_id` in the JSON view identifies the link that supplied its object. The
claim follows that link's split assignment, even if the parent later relinks. A record with a link
of its own follows the link that it had when the version was read. A complete chain runs
from the fact through its claim and change set to the version's fetch and archive record ID.
`receipts` lists outbound exchange receipts from
`$DATA_DIR/exchange/<counterpart>/ledger-v1.jsonl` for the covered KN IDs. A receipt outside the
audience is counted in `withheld.receipts` and left out of `receipts`.

`lineage(state, rows, reference, field_id=..., audience=..., receipts=..., receipt_withheld=...)`
builds the same view for other read-only callers. The caller supplies receipts already limited to
the audience and field. `rows` implements `kn.evidence.lineage.EvidenceRows`;
`SqlEvidenceRows(connection)` reads the registered evidence tables in the caller's transaction.

## Storage and wire contracts

Registered ODCS contract `kn.core.identity` lives in
`src/kn/contracts/resources/identity/1.0.0.json`. It adds eleven tables and 79 stable fields to the
editable `1.0.0` development baseline. `make contract-compile` derives the SQLAlchemy/PostgreSQL,
Pydantic, wire and engine artifacts under `generated/contracts/kn.core.identity/`.

| Table | Content |
| --- | --- |
| `objects` | KN UUIDv7, lifecycle state, anchoring source record, mint event, revision event and current single redirect |
| `object_classes` | One row for each class of an object and source record that states it, with evidence, validity and the event that ended it. A class from a review has no record |
| `identifiers` | Namespace/native value, issuer, authority level, half-open validity and evidence |
| `attributes` | Original and normalized values, field ID, normalizer, profile digest and evidence |
| `source_records` | `srcrecord` key of the source and its key, original source/key and last-seen instant |
| `source_versions` | Opaque version, content/per-field hashes, source/observed times, fetch/archive references and code digest |
| `links` | Historical and current record ownership, method, score/probability, profile version/digest, match/decision and closing event |
| `matches` | Candidate set, features, comparator outcomes/weights, scores/probabilities, selected candidate and decision/profile references |
| `change_sets` | Record-version reference and per-field added/changed/unchanged/emptied/not-stated classifications and hashes |
| `lifecycle_events` | Ordered immutable event projection with actor, reason, evidence, time, decision reference and complete canonical payload |
| `redirects` | Flattened terminal successors; a split can have several |

A `record_seen` event has no table of its own. Its `lifecycle_events` row keeps the sighting, and
`source_records.last_seen` is the latest observed time of the record's versions and sightings.

The [wire contracts](../../../contracts/core/identity/README.md) bind immutable Pydantic payloads, a
closed versioned event envelope and match profiles. Every match event carries a trace. It records
the source version, request digest, route, prior, expected follow-up count and minted KN ID when
applicable. A review match also carries its observation and profile. Every attribute event names its
contributing source record. The SQL `attributes` table does not project it;
`lifecycle_events.event_json` keeps it. The SQL match ID identifies the corresponding
`lifecycle_events` row. `kn identity history KN_ID` includes matches involving that object as a
candidate or mint target.

Objects and source records declare `kn.identity`; the local `identity.anchor-v1` reference describes
exact anchor uniqueness, without supplying a class's scored profile. Every table declares shared
`kn.humanVerification` coverage. External version-bound review uses the shared resolver; lifecycle
events declare decision-log coverage. The current `objects.revision_event` comes from durable
history. Retire, restore, merge, split and reclassify events revise affected objects, including
survivors, successors and redirect ancestors when applicable. The shared
[verification read](evidence-model.md#current-verification-reads) binds reviews to that revision.
Lifecycle workflow approvals use their own purpose and versions.

## Match resolution

Use `kn.identity.matching.ingest.submit(connection, journal, profile, observation, actor=...,
evidence=...)` from a trusted source adapter in a caller-owned PostgreSQL transaction. The
`Observation` carries a `SourceKey`, opaque version, time with offset, mapped field readings and
optional authoritative keys. The adapter supplies the authority
classification and exact namespace, issuer and native value for authoritative keys, such as an
LEI or a reviewed manufacturer-plus-MPN key. The adapter also supplies the trusted actor and
archive evidence reference. Include the issuing jurisdiction in `organization.tax_id`.

Load the reviewed class JSON with `Profile.model_validate_json`. The seven profiles cover
organizations, product families, product models, manufacturer parts, orderable variants, supplier
offers and document references. Organizations block on LEI, jurisdiction-qualified tax ID with
country, registrable domain, or normalized legal name. Parts block on manufacturer plus
normalized MPN and compare the normalized MPN, so case and surrounding blanks never make a
second part (profile `1.1.0`). Variants block on part plus packaging or ordering suffix. Offers
block on supplier plus SKU, the supply contract's unique key, and the orderable variant
discriminates, so a known SKU that names another variant waits for review (profile `1.1.0`). The
[supply identity keys](part-supply-model.md#identity-keys) give the cases. Families and
models block on manufacturer plus name, and their names never discriminate, so they link only
through source anchors or review. Document references block on SHA-256, URI, or publisher number
plus revision. Use resolved KN IDs for manufacturer, parent part, supplier and orderable
references. Domains use the pinned local Public Suffix List, including private suffixes, and IDNA
normalization without network access. [Match profile files](../../../contracts/core/identity/README.md).

### Public identifiers

An authoritative key and a recorded identifier use the same name and value in the index, the
journal and qualified lineage lookups. The short name and the listed field names are
interchangeable, ignoring case and outer whitespace. The issuer stays as stated but does not
distinguish public keys. Other namespaces keep their exact name, issuer and value, including the
scoped natural keys of the pinned InvenTree import.

| Stored name | Other names | Accepted value and stored spelling |
| --- | --- | --- |
| `lei` | `organization.lei` | 18 uppercase letters or digits and two MOD 97-10 check digits. Lowercase letters become uppercase. |
| `gtin` | `part.gtin`, `variant.gtin` | 8, 12, 13 or 14 digits with a valid check digit. Left-pad with zeros to 14 digits. |
| `cospar` | `space.spacecraft.cospar_id` | Four digits, a hyphen, three digits and one to three letters, stored in uppercase. |
| `norad` | `space.spacecraft.norad_id` | One to nine digits representing a positive catalog number. Drop leading zeros. |

These are local format checks. KN does not query registries. `kn.identity.issuers` uses the match
profile normalizers `gtin-v1` and `upper-identifier-v1`, which trim outer whitespace. An attribute
alone keeps its profile authority. Calibration groups by the same keys and masks the profile fields
that supplied the proof.

The source mapper treats empty fields as absent from identity matching. A malformed public key or a
repeated key in one observation reports `value_invalid` for the row before any lookup, even when
another key is valid. Other rows follow the source's quality policy. The archived input and original
field readings retain their spellings. Recreate earlier development journals from their sources.

`tests/identity/test_issuers.py` checks both arrival orders, late observations, retries, merge
proof, lineage and calibration. `tests/engine/test_public_identifiers.py` checks row rejection and
compares objects and claims through a repeat load and archive rebuilds.

### Resolution order

The resolver checks exact current authoritative identifiers first, then the record's existing
ownership. An identifier interval starts at its first observation, so an observation earlier than
every recorded interval of the identifier belongs to the earliest holder; one that falls between two
holders goes to review.
Contradictory authoritative targets, an occupied identifier with a mismatched class, and a conflict
with current ownership go to review. A new binding or mint stores the match reference in
`identity.links`. Existing links retain their original IDs. Successful decisions record declared
attribute readings and previously unregistered authoritative keys. At an observation instant each
candidate has one view per contributing source record, holding that record's latest reading of each
field at or before the instant. A record whose readings all come later contributes its earliest
reading, so an older observation that arrives late still finds the candidate. A record keeps its
view through merges and splits, and one record's newer reading never hides another record's. A
reading that holds the KN ID of a merged object counts as its survivor, for blocking, scores and the
check of a changed attribute. Conflicting readings of one record at the same latest time leave that
field missing in its view. Readings recorded without a source record form one view of their own.

Scoring blocks on complete normalized keys in any view, scores each blocked view and keeps the
highest-scoring one. Of equal scores it keeps a view that disagrees on a discriminating attribute,
so the tie goes to review, then the first by compared values, and then the record journaled first.
The order of record keys and the values of compared KN IDs take no part
(`tests/identity/test_match_key_independence.py`). It records that view's comparator input values,
outcome and natural-log likelihood weight `ln(m/u)`. Missing or unusable values contribute zero. The
posterior combines the sum and the profile prior. Candidates are ordered by descending score and
ascending KN ID. A scored link requires a calibrated profile, the link threshold, agreement on a
discriminating attribute with no discriminating attribute disagreeing, and a unique lead that meets
the margin in posterior probability. Candidates reaching the review threshold go to review when
these gates fail. In the absence of a qualifying candidate the resolver mints a new UUIDv7. All
seven supplied profiles are uncalibrated. Name and description fields cannot discriminate, and
profile validation rejects a link threshold reachable by nondiscriminating evidence alone.

A record keeps its object when its link has closed. The last link that a retirement closed, or the
anchor of an object without links, names the object, and redirects lead to its present successors
(`kn.identity.matching.former`). An active object takes the record without a question. A retired
object leaves it out with the decision `left_out` and the route `retired`. After a split without a
link the successors are the candidates of a review.

### Entity classes

An object has one or more entity classes under one KN ID, all of the same rank
(`kn.identity.classes`). The class of a record, not of its object, selects the match profile, the
contract fields and the counterpart resource:

- An authoritative identifier, an existing link or a natural key of InvenTree finds the object whatever
  its classes are. A class that the object lacks is added with the evidence of the record, in a
  `class_stated` event that follows the link. No review is needed, also when the class had ended.
- A scored match compares only objects that have the class of the record, so it never links across
  classes.
- Two classes of a pair in `semantic.disjoint_classes` never meet in one object
  (`kn.identity.disjoint`). A record that would join them goes to review as a conflict, and such a
  merge, split, reclassification or accepted match is refused. The rule applies to new changes only.
  A replay does not check it, so a new pair never makes an existing journal unreadable. The packaged
  `src/kn/semantic/resources/core.json` declares that `core.organization` is disjoint from the six
  other core classes. A class without a row there has no pair, and a new row needs no code change.
- A merge gives the survivor the classes of both. A split gives each successor the classes that its
  links state. The former object still shows what it was.
- An unlinked record takes its statement along, except the last one of the object.

`kn identity show`, the lineage and the package export state every class with its validity. The
database keeps the rows of ended classes.

A receipt returns the match digest, stored match and bound KN ID, with an empty KN ID for review. An
engine load resolves an observation that waits for a review again, because the candidates can have
changed. Any other retried observation returns its original receipt, whose KN ID can since have been
merged or split; resolve it before storing it outside KN. Review candidates are durable match rows
consumed by the [review queue](evidence-model.md#operator-review-queue). New review matches retain
the original observation and profile for accepted link/key/attribute registration. For verification,
`kn.identity.matching.scoring.verify_match(profile, match)` checks the profile digest and version,
reruns the comparators on the recorded inputs, and reproduces the score and probability. Exact
shortcuts record the matched identifier or source key, with a weight and score of zero and a
probability of one. The pure `matching.resolve.resolve` API computes a decision over a supplied
state without writing.

## Match calibration

`kn identity calibrate` writes a per-class report under `$DATA_DIR/identity-eval/<run-id>/`. Without
`--samples`, the run reads the identity journal and the latest archived InvenTree import of each
enabled source. `--samples` takes a JSON Lines file of calibration samples. The report gives
precision and recall at the review and link thresholds, auto-link precision and recall under the
[match resolution](#match-resolution) gates, and calibration error in ten probability bands. Folds,
and the neighbours that make negative pairs for records without a blocking key, follow what the
records state and then the order in which they are listed. Record keys, and the values of KN IDs
that a record states, such as the maker of a part, take no part, so a report is the same under any
key scheme. Proven groups that state the same take the following folds in the order in which they
are listed. At a threshold, every candidate that shares the leading score counts as predicted.
Fitted Fellegi-Sunter weights are scored on held-out folds and recorded beside the shipped profile;
the run never rewrites a profile. A class meets the gate only when auto-link precision is at least
0.99 on at least 200 held-out positive pairs. Marking a profile `calibrated` remains a reviewed
profile edit that cites the report.

Ground truth is a pair that shares an authoritative identifier, or a reviewer `same_as` label.
Those identifiers are masked before scoring. Records that carry identifiers and belong to
different proven components are negatives. The InvenTree development, test and candidate stacks
are synthetic and are not calibration samples.

A journal identifier names its object, not the record that stated it, so a journal sample carries
the authoritative identifiers of the object its record links to. An object that holds or ever held
a `scored_match` link gives none of its records an identifier: that link was decided by the scores
under measurement, and its record may have brought identifiers of its own. Such records stay in
the run as unlabeled samples. An archived InvenTree listing gives each record its own natural key
instead (`tests/identity/test_calibration_journal.py`, `tests/identity/test_calibration.py`).

The run `0117-identity-match-calibration` replayed the enabled `vl-itree` imports and the empty
identity journal. Live `vl-itree` still held 0 objects in every allowlisted resource, so every
class had 0 held-out positive pairs and stayed `review_only`. Exact authoritative keys still
link. See [record 0117](../records/0117-object-identity-identity-match-calibration.md).

## Partial-update tracking

Use `kn.identity.tracking.writer.track(connection, journal, delivery, actor=..., clock=...)` from a
trusted source adapter in a caller-owned PostgreSQL READ COMMITTED transaction, after the record
or its parent is linked. A `Delivery` names the `SourceKey`, an optional parent record of the same
source, the source version and updated time, the `ordering`, the fetch ID, archive record ID,
fetch time, origin URI, locator kind, rights, code and contract digests, assertion type, evidence
class. Supply scalar fields in `statements` and fields with an `accumulate` update policy in
`sets`. Each field ID appears once per delivery. A scalar `Statement` holds a typed claim value,
or null when the source stated it empty, with the original value and unit, conditions and locator.
A `SetStatement(field_id=..., locator=..., items=...)` holds the complete membership the record
states for that field. Each `SetItem` holds a typed value and its own locator, with optional
original value, unit and conditions. The set locator identifies the list when a member is dropped.
Use `items=()` for a stated empty list and omit a field whose membership the record did not state.
Blank text and `source_empty` are refused as input values. Set members also refuse other missing
reasons and duplicate member keys.

Scalar statements and set members accept optional `event`, `published`, `valid_from` and
`valid_to` as `kn.evidence.records.Time(at=..., precision=...)`. Offset instants normalize to UTC,
and a validity interval with both bounds must be nonempty. The claim keeps every stated time and
its precision. The fetch time supplies the observed time. Source updated time orders record
versions independently of how canonical selection compares their claims.

`kn.identity.tracking.mapping` reads a reviewed crawler mapping. `record_key` keeps one key field's
exact text, or joins several as a canonical JSON array, and reports `record_key_missing`.
`version` and `updated_at` read the version field and the `updated_at` time field; a naive time
needs the field's declared zone and otherwise reports `time_invalid`. `stated` returns the mapped
fields a record states, with null, blank, empty list and empty object values marked empty.
`ordering` chooses `version` for a version field that is not the updated time, `updated` for an
updated time field, and `fetch` otherwise.

Versions of one record order by the numeric source version or the source updated time, then fetch
time, then the version text that the source stated, then journal position. Under `fetch` ordering
a delivery takes no source version. KN names each version after its fetch, and that name says nothing
about order. Two such versions at one instant follow the journal. Under `updated` ordering, a
stated version comes after an unversioned one. A change set makes at most one claim of a version for
a field or set member. If the evidence tables hold several, the delivery is refused before the
journal changes. Each field hash covers the typed value, original value, original unit, conditions
and any stated times with their precision. A `scheduled` revision kind is part of that hash;
`correction` and an omitted kind hash alike. An empty statement hashes alike whatever its original
text. A set member key is a `setitem` key of its normalized typed value and conditions. Original
text, unit conversion rule, times and locators do not affect member identity. Each set hash binds
the ordered list of member keys and their reading hashes, so source list order has no effect.
Partial versions compare stated fields or members with their latest claims:

| Class | Condition | Evidence rows |
| --- | --- | --- |
| `added` | First claim for a field or member | New claim |
| `changed` | Reading hash changed, or a removed member reappears | New claim superseding the record's previous claim, keeping the reading's `revision_kind` |
| `unchanged` | The same hash as the previous claim | Confirmation of that claim with the new version, fetch and observed time |
| `emptied` | A scalar field is stated empty after a value | New `source_empty` claim superseding the previous one |
| `removed` | A stated set omits a previously supported member | New `source_empty` claim superseding only this record's claim for the member |
| `not_stated` | Field omitted, or a scalar first stated empty with nothing to clear | None |
| `outdated` | A field of a late version that cannot be placed before a newer one | None |

**Late versions.** The claims of a field or set member stand in the declared order of the
observations that state them (`kn.identity.tracking.slots`). An observation is one fetch of a version:
the one that recorded it, or a later sighting. Where the source names no version, a sighting has a place
of its own at its later time (`kn.identity.tracking.order`). A named version keeps its place.

A version is late when a newer observation arrived before it. Its change set has the outcome `history`
and names the next observation in `before`. Each of its fields is compared with the claim before its
place (`kn.identity.tracking.fields`):

- The late value equals that of the claim before or after it. It is `unchanged` and confirms that claim.
- The late value differs. It is `added`, `changed` or `emptied` as in an arrival in order. Its claim
  supersedes the one before it and names the one after it in `precedes`. That claim then follows the
  late one (`kn.evidence.supersession.followers`), and a scheduled change keeps its start.
- Newer observations repeated the value before the late one, or left the field or member empty when
  it had no value. They state their reading again after the late claim. The change names the first
  observation of each such group in `restated_by`, and the change set makes a claim for it with the
  evidence of that observation. Only the last repeat of the group is confirmed again, so a late
  value among thousands of sightings writes a constant number of rows.
- The late value is `outdated` and gets no claim in two cases: a late set before a newer version that
  states the field as one value, and a value whose newer repeats lost their evidence in a withdrawal.
  Without the claim of the repeat the late value would become the current one.

The newer delivery is over by then, so each `version_recorded` payload keeps its empty statements in
`blanks`: the locator, original value, conditions and times of every scalar stated empty and of every
set, with the origin URI, rights and classes that they share. A repeated value comes from the stored
claim with the same reading, and its evidence from the stored confirmation. `kn lineage` leaves
`blanks` out, because their claims show the same content under the rights of the audience.

No claim is recorded before the one that it supersedes. A version whose change set was not journaled
has claimed nothing, so other versions ignore it until its retry, which compares it with the versions
that arrived in between. A rebuild replays the versions in the order of their loads, also when the
clock was set back between two fetches, so it finds the claims that each late version was compared with.

The pages can be withdrawn apart. When the page of the late value is gone, a rebuild finds only the
identity of its claim, and the replay of the observations around it writes the claims that state
their reading again (`kn.identity.tracking.late`). When the page of
the newer version was withdrawn before the late one arrives, its emptied claim gets a withdrawal
receipt and no row in the same load (`kn.engine.claim_withdrawals.leave_out`), and the field has no
value.

For a record that formerly tracked an `accumulate` field as a scalar, its first set statement
supersedes the scalar claim and establishes set tracking for future current versions. Replay those
earlier deliveries with their original scalar shape. A dropped member stays in the projected
union while another record still supports it. [Canonical selection](evidence-model.md#canonical-selection)

The change set records scalar fields and member-level changes. It is a journal event citing its
version, which carries the fetch ID, archive record ID and code digest. Events refuse a fetch or
archive record ID of [another form](data-contracts/keys.md#text-forms-at-each-boundary). A set field
hash nests its member hashes, including an empty list for a stated empty set. Claims cite the
version and change set. Set claims also store the member as `source_item_key` so retries and
confirmations address the exact claim. A delivery whose content equals the current version without a
new source version, or a repeat of a recorded source version in another fetch, appends a
`record_seen` event instead of a version. It advances `last_seen` and confirms the current claims. A
sighting confirms the claims that hold at its place. A late one names the next observation in
`before`. A record that stops appearing keeps its claims, its `last_seen` stops advancing and
nothing is deleted.

A record with an active link claims about its owner, following merges and splits; a weak-key
fragment without one uses its parent record's link. The fragment's `version_recorded` payload
includes the optional `parent_link_id` of that link. It must identify an active link of another
record in the same source at that journal position. Later versions use the link active at their own
journal position. Tracking never runs the matcher, and an unlinked record is refused. Claims and
confirmations are validated before the journal append. The same delivery retried after a rollback
reuses its journaled version and change set and completes the evidence rows. A rerun writes nothing
new and keeps the claims the version already made, even after a split or parent relink. A recorded
source version delivered again with different content is refused, as is a missing previous claim.

The parent link is in the canonical lifecycle event payload. Split assignments still name links,
identifiers and attributes. The fragment claim retains its recorded KN ID and resolves under the
successor that inherited its parent link. If the recorded link has no terminal owner, placement can
use the latest link of the parent that names a terminal successor, also when that link has ended. A
link that a person chooses after the split therefore moves the earlier claims, and the facts settle
with it. A retirement or an unlink moves none, and a link that ended before its object became a
successor does not count. Lineage and [fact refresh](evidence-model.md#fact-projection) use the same
placement.

Replay checks that change-set hashes are consistent with their class and match their version's
field or member hashes. It requires every stated member to have a matching change, or its set to be
outdated. The observation in `before` must belong to the same record and be tracked. Those in
`restated_by` must be tracked too, state the field and hold another reading than the late one. Replay
also validates sightings against known versions and fetches.
`kn.identity.tracking.changes.prepare` plans a delivery against a locked journal without writing.

## Durable journal and minting

`kn.identity.journal.Journal(data_dir)` owns `$DATA_DIR/identity/events-v1.jsonl`. Files and directories
are private, appends use an exclusive file lock, and the file and directory entries are fsynced
before SQL projection. Entries use canonical ASCII JSON with escaped source text. The envelope
hash binds a contiguous sequence and predecessor digest. Torn lines, malformed events, altered
content, unknown versions, sequence gaps and symlink paths refuse without rewriting history.
Only an operator-owned local journal is a trusted replay input; importers must not copy external
logs or untrusted actor strings into it.

Inside `Journal.locked()`, `LockedJournal.mint(anchor, entity_class, occurred_at=..., actor=...,
reason=..., evidence=...)` mints a random UUIDv7 once per exact `SourceKey(source, key)`. The ID is
stored in the event before it is returned. Retries, including concurrent callers, return the
original ID; a changed class for the same anchor refuses. The minted class is the first one of the
object. IDs display as `kn:<uuid>`, preserve the
first-sight UTC milliseconds and use 74 random bits. IDs are never derived from labels. Numeric
looking record keys retain leading zeroes, and the source is part of their identity.

`new_id` computes the milliseconds with integer arithmetic and drops any smaller fraction. An
instant before 1970 or without a UTC offset is refused with `ValueError` before any identity event
or review decision is written. Replay never recomputes an ID, so an ID in the journal keeps its
value even when its timestamp differs from its event's millisecond. The journal sequence defines
event order; no code orders events by ID.

## Replay and integrity

`kn.identity.store.apply(connection, journal, write)` acquires the identity transaction advisory
lock, validates the SQL event prefix, invokes the append or mint callback, and projects the
durable suffix in a savepoint. Ordinary writes append event rows and update the affected objects,
source records, ownership, links and redirects. The writer closes old links before inserting
replacement active links. Tracking uses the same incremental write path.

Reuse a `Journal` instance across submissions. It retains validated state and matching indexes
under the file lock. A changed file identity, size or modification stamp triggers full validation
before reuse. An invalid batch leaves the durable prefix intact. Matching selects candidates
through indexed authoritative keys, source links and historical blocking values. It
checks each candidate's current owner, classes and as-of values per contributing record before
scoring. Retry validation uses the link and identifier history as of the original decision.

Callers own short PostgreSQL READ COMMITTED transactions and commit after application. Appends
and fsync precede SQL, so a rollback can leave a pending suffix. The next successful write projects
that suffix with its original IDs, actor, time and decision. The disposable
`identity.projection_checkpoint` records the validated SQL event prefix in the same transaction.
SQL updates, deletes and truncation of event rows invalidate it. Unverified SQL rows are compared
with the journal before a new append. Divergent or ahead SQL history refuses.

Each write checks the deferred identity foreign keys before it returns. PostgreSQL caches the plan of
such a check for the session, and a plan made while a referenced table filled one page scans the whole
table after it has grown. The store therefore discards the session's cached plans before the check
(`DISCARD PLANS`), so every check uses the primary key index of a grown table. PostgreSQL also walks
the foreign key events that the open transaction has already fired, so the check costs more when one
transaction holds many writes. Commit after each write or small batch.

`store.replay(connection, journal)` validates the whole journal and SQL event prefix, then
replaces the disposable projection and checks deferred references. It returns the validated
`State`. `State.resolve(id)` returns terminal successors, including retired IDs or multiple split
successors. Unknown IDs fail. Replaying the same history produces identical rows.

The pure replay validator in `state.py` and `transitions.py` enforces:

- No reused KN ID or anchoring record, even after retirement, merging or splitting.
- One active link per source record, with new links only to active objects. PostgreSQL also enforces
  active-record uniqueness through the compiled `whereNull: ended_event` partial unique index.
- Identifier namespace/value intervals never overlap; validity is half-open, so adjacent intervals
  can use the same identifier. Authority levels stay distinct.
- Merge targets are active, distinct objects. Merged and split states are
  terminal. Replay maintains flattened terminal successors for a single lookup, including
  converging split branches.
- A split names at least two distinct active objects and assigns every current link, identifier and
  attribute to exactly one successor.
- A reclassification adds a class that the object lacks, ends one that it has, or does both, and leaves
  at least one.
- Retirement closes active links. Restore permits a retired object without a successor. The next load
  links its records again. Every merge, split, reclassification and restoration cites the accepted
  review, and the journal refuses one without it.
- Record versions are unique per source key. Older observations remain history without reducing
  `last_seen`. Change sets cite an existing version once with consistent field hashes. Sightings
  cite a known version once per other fetch. Scored links cite a stored match with the same record,
  selected candidate, score, probability and profile version/digest.

SQL primary/foreign keys, enums, unique anchors/versions and the active-link index supplement these
checks. Temporal overlap and lifecycle semantics are enforced at the journal/application boundary;
loaders must use that boundary. The local journal and database administration remain trusted.
Explicit replay repairs disposable rows from the durable history. Anchor, ownership, identifier,
record version, change set and match request indexes support validation during replay.

Matching validates its full event batch before appending. Retry the same observation and profile
to reuse the original event digest and KN ID after a SQL rollback. A complete journal prefix of
an interrupted match can be finished by the same retry. New match requests, lifecycle mutations,
registry mints and other journal appends return a pending match error until that retry completes.
A journal written before this check could contain another operation after the incomplete batch;
its retry then refuses as a diverged suffix. The usual torn-line integrity checks apply.

## Reviewed writes and recovery

`kn.identity.lifecycle.submit` takes a trusted authenticator and applies the shared
[review protocol](evidence-model.md#trusted-decision-application) inside the identity writer lock.
The accepted `workflow` decision binds the normalized transition, the preceding identity event
digest, and the reviewer, reason, evidence and exact performed time. The decision journal is
fsynced first. The identity journal event then cites `identity-review:<decision_id>` and is
fsynced before SQL state is committed. Replay checks both journals and restores the referenced
decisions alongside identity rows. Rebuild takes the identity lock, then the review lock, before
replacing schemas. Keep both journals together for rebuilds.

Retry with the same reviewer, request ID, operation, performed time, reason and evidence. An
applied request returns the original event even after later transitions. If only the decision was
written, the same request can finish against the same identity head. If the head has advanced,
inspect the current state and submit a newly reviewed request. A decision by itself never changes
ownership. A changed identity head between terminal confirmation and submission refuses the
operation.

## Rebuild and verification

`kn db rebuild` replays identity before reviewed seeds and any later raw-record replay. It uses
`DATA_DIR` from the environment, resolving relative paths from the project root, or `.data` by
default. `make db-rebuild` first loads `.env` through the shared shell helpers. Python callers can
pass `rebuild(connection, data_dir=path)`. Rebuild takes the identity lock before dropping schemas;
a replay or seed failure restores the complete previous SQL state. Raw replay remains planned.

`tests/identity/` covers every event kind, invalid transitions, namespace validity, typed schemas,
profile structure, source key preservation, the review decision of each change, terminal
authorization, journal damage, retries and concurrent minting. `test_minting.py` covers exact
milliseconds, refused instants, distinct IDs within one millisecond and unchanged replay of existing
IDs. `tests/integration/test_identity.py` and `test_identity_database.py` check repeated replay,
complete database-drop recovery through the CLI, concurrent SQL writers, caught SQL errors, pending
replay, malformed-log rebuild rollback, SQL/log disagreement and the partial index.
`tests/integration/test_identity_lifecycle*.py` check CLI writes, the refusal of disjoint classes,
interrupted appends, stale requests and repeat rebuilds with the original decision IDs.
`make test-bilingual` compares identity lookups and command help with the English goldens.
`tests/identity/test_match*.py` cover the labeled match fixtures, profile safety, comparators, exact
and scored precedence, retries and concurrent writes. `test_match_order.py` submits the
organization, part and variant fixtures in every order and compares objects and decision counts, and
checks late observations, an identifier seen before or between its holders, and the discriminator
veto. `test_object_classes.py` and `tests/integration/test_entity_classes.py` submit records of
three classes in every order and check ended classes, merges, splits and a rebuild.
`test_match_registry.py` covers per-record views after merges, splits and identifier links.
`test_input_producers.py` fails when a field of an identity input has no production code that gives
it. The PostgreSQL matching fixture checks projection, rollback recovery and rebuild of recorded
match receipts. `tests/integration/test_identity_resolution.py` merges, splits and submits a
name-only match, then compares every identity row and review decision across two rebuilds and a
schema drop. It also refuses a lifecycle mutation while a match batch is incomplete.
`tests/identity/test_replay_scale.py` fails when
[replay or row projection](#replay-and-projection-scale-check) grows faster than the history.
`tests/identity/test_tracking*.py` cover every change class, partial, emptied, omitted and
first-empty fields, records that stop appearing, identical re-deliveries, late versions, numeric and
updated ordering, fragments, retries, interrupted versions, reruns after a merge, mapping inputs and
replay checks. `tests/identity/test_late_versions.py` brings three versions in every order, for each
combination of a field that is stated, emptied or omitted, and compares the current claims, facts
and open reviews. It does the same for sets, for a merge at each point, for an interrupted version
and for a rebuild in capture order. `test_late_schedules.py` and `test_repeated_values.py` do so for
scheduled changes at every valid time and for a second source under each update policy.
`test_sightings.py` does so for pages that are seen again, and `test_late_withdrawals.py` rebuilds
without each page around a late value. `tests/integration/test_late_claims.py` and
`tests/engine/test_late_pages.py` repeat the orders in PostgreSQL and through archived pages, each
with two rebuilds, and withdraw the pages around the late value.
`tests/integration/test_identity_tracking.py` tracks a delivery sequence through PostgreSQL after a
rolled-back first attempt, checks current claims, confirmations, `last_seen` and change-set rows,
and compares identity rows after a schema drop and rebuild. `tests/identity/test_lineage*.py` check
complete chains to archive record IDs for every fixture object, a late version and an omitted field
through the selected fact, a fragment claim after a split, a merged ID against its survivor, a
partial update with a sighting, a two-source conflict, split successors, withheld claims, facts,
excerpts, attributes and match features, qualified and ambiguous identifiers, reported gaps, and the
CLI refusals before any database access. `tests/e2e/test_lineage_cli.py` compares four lookups with
the [English lineage goldens](../../../tests/e2e/fixtures/lineage-cli.json).
`tests/integration/test_lineage_cli.py` stores the same fixture in PostgreSQL and checks that the
CLI matches the text goldens and structured results through a read-only transaction.
`tests/integration/test_tracked_claim_projection.py` rolls back a fragment write, reviews the
parent's split, retries the delivery, and refreshes the successor's fact and lineage in the same
database. `make model-baseline` now includes identity history before SATCOM import and compares
every registered column after two rebuilds. Run `make ci` and `make test-integration` against local
PostGIS. `tests/integration/test_identity_write_scale.py` measures warm submits after committed
loads of 5,000 and 50,000 synthetic organizations. It prepares the observation and profile first. An
ordinary warm submit logs elapsed and client CPU time. Core placement affects both and timing alone
cannot isolate a change in work.

The [target-host performance gate](../plan.md#performance-gate) still requires the warm median at
50,000 objects to stay within twice the median at 5,000. Earlier isolated runs exceeded this limit
on unchanged revisions `bc8588a` (2.359 times) and `95a9aa2` (2.28 times). The local test checks
work counts separately.

The heavy test compares the largest count at 50,000 with the smallest at 5,000 across five submits
before and five after an explicit `ANALYZE`. Statements, scans, rows, KN steps, history elements and
bytes read must not increase. Blocks can grow up to twice with index depth. The regular test at 500
and 1,500 objects plants a table scan, replay, event copy and journal file read, measuring each
above an ordinary write of its size. It also checks rejection of a second connection and a native
Pydantic read of the full history.

The counters cover the submitting thread, its guarded cached state and the caller's PostgreSQL
transaction. They require Linux `/proc/thread-self/io` and a free `sys.monitoring` slot. The file
count includes other reads on the thread. Proxies preserve bounded lookups and expose traversal.
Unsupported native consumers can fail on the proxy. Sets, containers inside a large mapping, other
processes, independent engines, `mmap` and database work without table reads remain outside this
check. Aggregate counts can hide offsetting changes. See the
[failure guide](../../guide/development.md#a-work-count-test-fails) and
[write scale record](../records/0143-object-identity-identity-write-scale-variance.md).

`tests/integration/test_identity_reference_check.py` counts the scans and index entries of one
submit's reference check at 2,000 and 50,000 objects, after the session cached its plans on a small
registry, and checks that a dangling reference is refused inside the submit. The suite also compares
incremental writes to two rebuilds after database drops. It covers untouched rows, SQL prefix
corruption, interrupted writes, retries and concurrent writers. See the
[reference check record](../records/0136-object-identity-identity-reference-check-scale.md) for
commands and measurements. `make ci-local` also includes the local SKOS gate.

### Replay and projection scale check

`tests/identity/test_replay_scale.py` counts the work of replay and of row projection separately, for
histories of 400 and 1,600 records (2,800 and 11,200 events). In each phase the KN steps and the
elements read must stay below eight times those of the small history. Linear work gives four times,
and one pass over the history per event about sixteen. The counts do not depend on CPU speed or core
placement. The elements are the entries read or moved in the input, in the list and mapping fields
of the state from its creation, in collections stored in those mappings, and in the projected rows.

The check fails when the input or a projected collection is not read completely, when code replaces
a watched collection with a plain one, when two measurements of a history differ, or when the rows
differ from an unobserved projection. The projection builds the redirect rows once as a new list, and
those are not watched. Native work on sets, on a list inside a record or object of the state, or on a
collection that a function builds for itself, is not counted either.

The full size is a `heavy` check, run by `make ci-release`. `make ci` runs the same measurement with
25 and 100 records. It plants scans and native bulk copies in each phase and requires that only the
planted phase fails, and that a fixed amount of extra work per event passes. See the
[replay scale record](../records/0145-object-identity-replay-scale-variance.md).

## Known limitations

Each entry names the open task that owns it.

- The roles of an organization come from two fixed lists instead of an open vocabulary. The planned
  task `object-classifications` owns this.
- A new `Journal` instance or a write by another instance requires full file validation. It takes
  about 1.4 s at 5,000 objects and 13 s at 50,000, once in each command that writes identity. The
  first scored request for each field and normalizer builds its blocking index, and broad blocking
  keys and long attribute histories can still produce expensive candidate sets. The planned task
  `performance-gate` measures this against a budget.
- Legal-name normalization removes only common trailing legal forms such as `Ltd`, `Inc` and `GmbH`.
  A leading form, such as the Ukrainian abbreviation for a limited liability company, stays in the
  name. Names never discriminate, so this affects only review recall. The planned task
  `manufacturer-name-resolution` owns this.
- Lineage shows only current fact versions, and it finds matches by a scan of the whole journal. The
  planned task `performance-gate` measures the lookup against a budget.
- Resolution is sequential. Of two similar records without a shared key, the first mints and the
  second opens review, so arrival order decides which one waits. A record in review registers no
  identifiers or attributes, and a later record with the same unregistered key can mint a duplicate.
  The planned task `engine-identity-decisions` owns this. Accepted matches register them through the
  [review queue](evidence-model.md#operator-review-queue).

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- The test proxy for a large mapping compares entries in its own insertion order. A plain dictionary
  on the left may use another order and stop earlier. The warm submit uses keyed lookups. Revisit
  this limitation if a write compares whole mappings or the counter flags a mapping comparison.
- [Development rebuild](ingestion-engine.md#rebuild-from-raw) reconstructs claims and confirmations
  from archived deliveries and journaled change sets. A repeated capture uses the link owner at
  its original journal position, even after a merge or relink. Keep withdrawal receipts with the
  journal so retained deliveries can still refer to claims whose payloads were removed.
- Ordering by source version requires numeric versions. A source with an opaque version string
  orders by its updated time or by fetch time.
- Record keys and archive record IDs are references that every lineage audience sees, as the
  [specification](../../design/spec.md#object-identity) states. A restricted audience sees no
  attribute, claim or feature value.
- A version that names no parent link, of a record without a link of its own, gives no durable
  relationship. After a split its claims belong to no successor, and lineage reports
  `claim_successor_missing` to an unrestricted audience. Tracking always records the parent link, so
  only a journal written by hand has such a version.
- A lifecycle command reads the review journal and, when an object has moved, the journal of each
  exchange counterpart once in full. The database work depends only on the changed objects.
- The matcher never merges by itself. A shared authoritative identifier on two records goes to
  review, and only a person's decision merges them.
- No class profile is calibrated. The authorized archives currently hold no identifier-bearing
  records, so scored matches stay in review. Reopen calibration when an enabled source supplies
  at least 200 held-out positive pairs for a class whose records keep scorable attributes after
  masking.
- An InvenTree listing cannot calibrate manufacturer parts, supplier offers, orderable variants or
  document references. Their samples hold only the attributes of their natural key (manufacturer
  and MPN, supplier and SKU, part and packaging, URI), which masking removes, so nothing is left
  to score. Their keys are scoped to company records of one instance, so positive pairs come only
  from duplicates inside that instance. Organizations keep their name and domain. Reopen when a
  source supplies identity attributes beyond those keys, such as package code or GTIN.
