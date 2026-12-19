# Topic investigation method

The [capability](spec.md#topic-investigations) answers one decision at a time. For example, a
terminal buyer may need a cheaper way to deliver a daily sensor reading. A successful downlink to a
portable station and a sensor uplink solve different parts of that problem. Start with the
required outcome before collecting examples. A topic investigation is a saved question profile;
it is unrelated to the space ontology's `Mission` class and to source-onboarding investigation
reports.

## Frame the decision

Store a reviewed profile under `domains/<domain>/investigations/<slug>/`. Profiles are reviewed
input files, like source configurations, and need no contract registry rule. Give each profile a
stable domain and slug, immutable revision, owner, audience, review interval and decision horizon.
Each question has a stable key, subject selectors, market, use case, baseline, alternatives,
falsifier, minimum evidence, minimum contrary search, units, matching keys, material change
threshold and expiry rule. Validate references against registered contracts. Reject unknown
selectors, cycles in prerequisite questions, missing units and thresholds without a direction.
Only allow declarative filters.

Break a large claim into questions with separate evidence requirements. For example, a buyer
can require compatibility AND available service AND acceptable delivered cost. Show which
condition fails or remains open. Never average away a missing prerequisite. Changing the
decision or comparator starts a new series with a link to its predecessor.

Combine prerequisite verdicts with these rules. An expired operand counts as `unresolved` in both.

| Combination | Result, checked in order |
| --- | --- |
| AND | Any `contradicted` gives `contradicted`; otherwise any `disputed` gives `disputed`; otherwise any `unresolved` gives `unresolved`; otherwise `supported` |
| OR | Any `supported` gives `supported`; otherwise any `disputed` gives `disputed`; otherwise any `unresolved` gives `unresolved`; otherwise `contradicted` |

## Gather and challenge

1. Search existing permitted claims by identity, alias, technology, relation, market and date.
   Record search terms, sources and versions checked, time window, exclusions and failed reads.
   Distinguish no match, stale source, denied access and no search yet.
2. For each gap queue a specific request with question, missing variable, desired source class,
   due date and owner. Prioritize gaps that could reverse a decision. Seek contrary observations
   and failed trials as deliberately as positive results. Route new leads through
   [source onboarding](../guide/source-onboarding.md). A URL or discovery hit grants no rights.
3. From approved captures or authorized local reports, propose atomic claims with original units,
   source locator, reported event time, collection time, test conditions and missing reasons.
   Keep model suggestions in review. Group copies, translations and reports citing the same
   experiment under one origin. Unknown independence cannot satisfy replication.
4. A reviewer links a claim as supporting, opposing or contextual to a question, recording scope,
   rationale, actor, time and supersession. Resolve identity before comparison. Keep disagreements
   visible. Prefer an applicable contract for terms and a controlled test for performance.
   Neither substitutes for the other. Review and origin-group decisions go to the domain
   decision journal.
5. Stop when the declared criteria pass, a falsifier holds or the review budget expires. A
   `supported` verdict also requires a logged contrary search that meets the profile's minimum:
   terms, sources, window and result. Publish a dated answer, strongest counterevidence,
   practical action within scope, limitations, next test and reopening trigger. An exhausted
   search leaves the question open.

## Track know-how

Operating know-how is knowledge to gather, not an experiment to run. A know-how claim states that
an action or configuration on a subject changes a quantity under stated conditions. For example,
enabling a direct IPv6 peer path on a satellite terminal model may lower round-trip time because
it avoids a relay. Know-how claims use a platform observation contract in the `evidence` schema,
so rights, withdrawal, corrections, supersession and origin grouping apply exactly as for any other
claim. The `investigation` schema keeps only links from questions to these claims. Each claim
holds:

- the subject: an object or a model, with the revision or firmware it applies to;
- the action or configuration, in the source's words and as a term from the controlled
  vocabularies that `kn vocabulary` manages;
- the affected quantity as a registered field ID, and the reported effect with direction,
  magnitude or range, baseline and unit as stated;
- the condition set: plan, region, application class, time window and other stated conditions;
- the evidence class: `vendor_documentation`, `independent_measurement`, `practitioner_report` or
  `anecdote`, with the claim locator;
- an optional link to a [mechanism card](constraint-discovery.md#constraint-gap-model).

**Intake.** Analysts add know-how rows to `domains/<domain>/curation/knowhow/` through the curated
file method. Each row sets assertion type `reported`, its evidence class, its condition set and
its cited page. A capture of the cited page is stored where the site's terms permit it, and the
capture becomes part of the evidence identity. Otherwise the row is reference-only and flagged
`not_archived`. Withdrawing a cited capture re-evaluates eligibility.

**Trust.** Trust is the claim's verification state (unreviewed, corroborated, verified, disputed or
rejected) plus its evidence class; no separate status is stored. Corroboration counts independent
origins, so copies of one report do not corroborate each other. A label such as "measured" is
shown only for an `independent_measurement` claim with stated conditions. A `not_archived` row is
never verified, never canonical and never meets a measured threshold. A reported effect never
becomes a measured value. Briefs list applicable know-how for the subject in question with its
verification state and evidence class. KN never runs or collects tests to establish know-how.

## Rebuild and monitor

| Record | Grain and durable references |
| --- | --- |
| Run manifest | Profile revision, valid-as-of time, known-by cutoff, identity-log position, input snapshot IDs, rule versions and review watermark. Kept under `runs/<run-id>/` as a durable, backed-up input |
| Evidence link | Question revision, claim ID, origin, stance and review event. Many questions can cite one claim |
| Know-how link | Question revision and the know-how claim it cites; the claim itself lives in the evidence model |
| Comparison | Matched observation IDs, condition key, baseline, transformation and uncertainty, or exclusion reason |
| Answer | Run, question and scenario, verdict, rationale, comparison and evidence links, selected claim keys and selection rule per operand, gaps and next review |
| Change | Prior and new answer IDs, changed dependency, reason and review status |

Answers, comparisons and changes live in the `investigation` platform schema and rebuild from the
profiles, decision journals, run manifests and evidence. Use shared identity, evidence, time and
verification contracts. Briefs fix knowledge time at the decision date and select each operand at
its own valid time, following [selection at a valid time](spec.md#selection-at-a-valid-time); a
tariff horizon evaluates each charge period separately. Replay resolves identities at the
manifest's identity-log position, so a later merge or split cannot change an earlier answer.
Lineage and "Why this fact?" explain an answer from its stored claim keys and selection rule. A
value derived from any restricted operand inherits the most restrictive rights class. A verdict
describes support for a proposition within its scope. It cannot change a source claim's
verification state. After eligibility and freshness checks, qualifying support and opposition
together mean disputed, opposition alone means contradicted, support alone means supported,
otherwise unresolved. Show expired evidence separately. A published recommendation requires
review of that answer.

On ingest, correction, review, expiry or profile revision, follow reverse links and rerun
selectors for new matches. A scheduled refresh with no new records also runs, so effective dates,
expiries and deadlines are noticed in quiet periods. Recompute affected questions and their
dependents. Queue one review per material transition in verdict, threshold crossing,
availability or freshness. Compare normalized content, excluding run timestamps. A retry with the
same manifest and transition key creates nothing, while every genuine change of state counts: a
change from A to B to A to B gives three transitions. A late correction changes what is known
today about an earlier date without rewriting yesterday's brief. Recheck rights before every read
or export. Invalidate cached derivatives on withdrawal and honor archive deletion rules even when
exact replay becomes impossible.

## Analyst tools

Proposed `kn investigate` commands validate profiles, list gaps, attach reviewed evidence, build a
brief, explain an answer and diff two runs. Keep parsing in the CLI. Put evaluation in a shared
typed service. Write regenerated brief artifacts under `$DATA_DIR/investigations/<run-id>/`.
Scheduled refresh invokes the same build. Display comparison inputs, exclusions and denominators
alongside results. Explain a derived value through its formula and each operand to the existing
fact lookup.

Expose read-only analytics views at answer, comparison, change and permitted evidence-link grain.
Aggregate before joining citations to avoid multiplying counts. From a catalog row or the system
dossier open related questions, select a change, compare alternatives, inspect a test and follow a
citation. Carry subject, market, date, revision and return filters in stable links. Offer a
separate entry by unresolved question for technologies with no catalog product yet. Keep review
writes in the CLI. Owner-private values appear only in CLI briefs and show as restricted in every
dashboard view. Never send raw records to Superset.

Mechanisms, opportunities and forecasts that span investigations follow the
[constraint discovery method](constraint-discovery.md).

## Glossary

| Term | Meaning |
| --- | --- |
| Known-by cutoff | The knowledge time up to which recorded claims are visible to a run |
| Valid-as-of time | The valid time at which a run selects evidence, normally the decision date |
| Review watermark | The latest review decision a run includes |
| Origin | The first report of an experiment or event; copies, translations and citations share it |
| Transition key | The question, scenario and new state that a queued review covers |
| Material transition | A change in verdict, threshold crossing, availability or freshness |
