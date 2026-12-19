# Topic mission method

The [capability](spec.md#topic-missions) answers one decision at a time. For example, a terminal
buyer may need a cheaper way to deliver a daily sensor reading. A successful downlink to a
portable station and a sensor uplink solve different parts of that problem. Start with the
required outcome before collecting examples.

## Frame the decision

Store a reviewed profile under `domains/<domain>/missions/<slug>/`. Give it a stable domain and
slug, immutable revision, owner, audience, review interval and decision horizon. Each question
has a stable key, subject selectors, market, use case, baseline, alternatives, falsifier,
minimum evidence, units, matching keys, material change threshold and expiry rule. Validate
references against registered contracts. Reject unknown selectors, cycles in prerequisite
questions, missing units and thresholds without a direction. Only allow declarative filters.

Break a large claim into questions with separate evidence requirements. For example, a buyer
can require compatibility AND available service AND acceptable delivered cost. Show which
condition fails or remains open. Never average away a missing prerequisite. Changing the
decision or comparator starts a new series with a link to its predecessor.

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
   Neither substitutes for the other.
5. Stop when the declared criteria pass, a falsifier holds or the review budget expires.
   Publish a dated answer, strongest counterevidence, practical action within scope, limitations,
   next test and reopening trigger. An exhausted search leaves the question open.

## Rebuild and monitor

| Record | Grain and durable references |
| --- | --- |
| Run manifest | Profile revision, valid-as-of time, known-by cutoff, input snapshot IDs, rule versions and review watermark |
| Evidence link | Question revision, claim ID, origin, stance and review event. Many questions can cite one claim |
| Comparison | Matched observation IDs, condition key, baseline, transformation and uncertainty, or exclusion reason |
| Answer | Run, question and scenario, verdict, rationale, comparison and evidence links, gaps and next review |
| Change | Prior and new answer IDs, changed dependency, reason and review status |

Use shared identity, evidence, time and verification contracts. A verdict describes support for
a proposition within its scope. It cannot change a source claim's verification state. After
eligibility and freshness checks, qualifying support and opposition together mean disputed,
opposition alone means contradicted, support alone means supported, otherwise unresolved.
Show expired evidence separately. A published recommendation requires review of that answer.

On ingest, correction, review, expiry or profile revision, follow reverse links and rerun
selectors for new matches. Recompute affected questions and their dependents. Queue one review
per material transition in verdict, threshold crossing, availability or freshness. Compare
normalized content, excluding run timestamps. Retry by manifest and transition key. A late
correction changes what is known today about an earlier date without rewriting yesterday's brief.
Recheck rights before every read or export. Invalidate cached derivatives on withdrawal and
honor archive deletion rules even when exact replay becomes impossible.

## Analyst tools

Proposed `kn mission` commands validate profiles, list gaps, attach reviewed evidence, build a
brief, explain an answer and diff two runs. Keep parsing in the CLI. Put evaluation in a shared
typed service. Write permitted run artifacts under `$DATA_DIR/missions/<run-id>/`. Scheduled
refresh invokes the same build. Display comparison inputs, exclusions and denominators alongside
results. Explain a derived value through its formula and each operand to the existing fact lookup.

Expose read-only analytics views at answer, comparison, change and permitted evidence-link grain.
Aggregate before joining citations to avoid multiplying counts. From a catalog row open related
questions, select a change, compare alternatives, inspect a test and follow a citation. Carry
subject, market, date, revision and return filters in stable links. Offer a separate entry by
unresolved question for technologies with no catalog product yet. Keep review writes in the CLI.
Show a restricted or empty state only where policy permits. Never send raw records to Superset.

## Discover mechanisms across domains

A topic names what to follow. A mechanism explains how something might work. Give each
mechanism a reviewed, versioned definition independent of product names and domains. A mission
can test several mechanisms and the same mechanism can recur in several missions. Link to
existing ontology IDs where applicable. A proposed analogy stays outside canonical identity.

Follow the chain in both directions.

1. **Detail.** Capture a measured change, unit, comparator, conditions and uncertainty. Keep the
   smallest useful observation, such as recovery time after loss of a coordinator. Record
   outliers, failures and null results. Keep the claim and test locator reachable.
2. **Mechanism.** Record actors, local inputs, decision rule, exchanged state, constraints,
   feedback delay, expected system effect and failure modes. Map each role to evidence or an
   explicit gap. Distinguish observation, proposed explanation and competing explanation.
3. **Transfer.** Search other domains by shared roles and constraints, even when terminology
   differs. Record which assumptions survive transfer, which break, and what experiment would
   separate the explanations. A similar label alone contributes no evidence.
4. **Opportunity.** Combine independent changes that may remove a bottleneck. State the user
   previously excluded, the minimum viable outcome, the enabling thresholds, remaining blockers,
   expected time window and cheapest falsifier. Cite every operand in a derived scenario.
   A new combination is a hypothesis even if every component has been demonstrated.
5. **Test.** Freeze the forecast and horizon before collecting outcomes. Append confirmed,
   refuted or unresolved assessments. Revisit descendants after correction without erasing
   earlier predictions. Retain failed hypotheses to prevent rediscovery under a new name.

### Worked example of self-organizing autonomous networks

Can disconnected nodes restore useful delivery without waiting for a central route update?
Compare a satellite contact network with a terrestrial sensor mesh. Map node, neighbor state,
buffer, local next-hop choice and destination receipt. Contact windows and long feedback delays
may invalidate a mesh assumption of simultaneous connectivity. A preloaded central schedule
can also survive controller loss. Seek a previously unplanned contact, evidence of local
adaptation and an end-to-end receipt. A radio link or autonomous tracking alone proves neither
distributed routing nor successful delivery.

Suppose cheaper nodes and lower idle power allow more relays. At fixed traffic, energy budget
and contact trace, compare static scheduling, centralized replanning and local forwarding.
Measure delivery before deadline, recovery time, control bytes, duplicate transmissions,
buffer loss and joules per distinct delivered message. Test partitions and stale neighbor
state. A faster recovery that exhausts the battery fails the use case. If local decisions
cannot be observed, keep the mechanism unresolved even when delivery improves.

### Find the next experiment

From a detail open the mechanism, competing explanations, analogous systems and opportunity
queue. From a hypothesis drill back to the weakest assumption, matched failures and primary
observations. Preserve the originating mission and date across domains. Apply access checks
before traversal, aggregation or model input. Never expose a hidden neighbor through counts.

Keep separate queues for high-impact uncertain ideas and evidence ready for a decision.
Within a fixed review budget, compare candidates on threshold margin, independent support,
remaining uncertainty and cost of the next test. Show tradeoffs and stable tie breaks.
Reserve a declared share for sparse signals. Popularity and repeated coverage cannot improve
priority. Models may suggest roles or counterexamples with input IDs and model version.
The same reviewed inputs must replay without inference.

Evaluate on time-split cases with frozen profiles, aliases and evidence available at cutoff.
Compare with a keyword watch at the same review budget. Count distinct later-supported leads
in the first K, false leads, unresolved cases, missed known outcomes, lead time and reviewer
minutes. Keep unresolved cases in the denominator and report coverage. A synthetic success
tests the method only. Claim discovery advantage only with a held-out historical comparison.
