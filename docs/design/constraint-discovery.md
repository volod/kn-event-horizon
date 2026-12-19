# Constraint discovery method

The [capability](spec.md#constraint-discovery) helps analysts notice when independent changes make
an earlier-rejected opportunity viable, and keeps an honest record of what they predicted. A topic
names what to follow. A mechanism explains how something might work. An opportunity states the
thresholds a candidate must cross to beat the best evidenced alternative. Each record is reviewed
and holds evidence references, never excerpts or protected values.

## Discover mechanisms across domains

Give each mechanism a reviewed, versioned definition independent of product names and domains.
A [topic investigation](topic-investigations.md) can test several mechanisms and the same
mechanism can recur in several investigations. Link to existing ontology IDs where applicable. A
proposed analogy stays outside canonical identity.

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
   previously excluded, the minimum viable outcome, the thresholds, remaining blockers, expected
   time window and cheapest falsifier. Cite every operand in a derived scenario. A new
   combination is a hypothesis even if every component has been demonstrated.
5. **Test.** Freeze the forecast and horizon before collecting outcomes. Append confirmed,
   refuted or ambiguous assessments. Revisit descendants after correction without erasing
   earlier predictions. Retain failed hypotheses to prevent rediscovery under a new name.

## Constraint-gap model

**Mechanism card.** A reviewed file in `discovery/mechanisms/` at the repository root. It names no
product or domain and records roles, local inputs, decision rule, exchanged state, constraints,
feedback delay, expected system effect, failure modes, competing explanations and a falsifier.

**Opportunity.** A reviewed file in `discovery/opportunities/`. It names the user who is excluded
today, the comparator and its thresholds, operands, next tests and a `watch` flag. The comparator
is the best evidenced option in a declared, dated candidate set, with a selection rule and a
coverage note. It never claims that the set is complete. The `investigation` platform schema holds
only computed gaps and statuses, rebuilt from these files and the evidence.

**Thresholds.** Each threshold has a type.

- **Numeric:** a quantity with unit, direction and threshold value, plus matching conditions. Its
  gap is the signed difference in that unit.
- **Categorical:** a required condition, such as service terms available in a market. Its gap is
  the list of unmet conditions.

Each threshold also records its operand and its next test. An operand is direct, an
evidence-backed value with an uncertainty interval, or derived, a stored expression over direct
operands that a typed Python service evaluates and explains operand by operand. A next test has a
description, an estimated cost in reviewer hours and the source of that estimate. A cash cost is
converted at a declared, dated rate in the opportunity file, and the original amount and currency
are kept.

**Met rule.**

- A numeric threshold is met only when its whole uncertainty interval lies past the threshold,
  and unmet when the whole interval falls short. An interval that straddles the threshold is
  unresolved, which leaves a dead band around it.
- A categorical threshold is met when every condition has supported evidence, and unmet when
  supported evidence contradicts a condition.
- A missing, expired or disputed operand or condition is unresolved.

**Status**, in order of precedence:

1. `unresolved`: any threshold is unresolved.
2. `open`: otherwise, any threshold is unmet.
3. `closed`: every threshold is met.

The `watch` flag, set by a reviewed change to the opportunity file, keeps a rejected opportunity
under watch. It does not change how status is computed.

**Recompute.** Ingest, correction, review or expiry recomputes dependents through reverse links. A
review is queued only when an opportunity changes status. Retries and repeated values queue
nothing, following the [transition rule](topic-investigations.md#rebuild-and-monitor).

**Counterfactual queries.** Traversal uses relational SQL with recursive CTEs (common table
expressions), with no graph server. Evaluation runs in the Python service. The queries answer:

- what must improve, and by how much;
- which evidence closed part of the gap;
- which unresolved or unmet threshold has the cheapest next test, ranked by reviewer hours with
  ties broken by threshold ID;
- which other opportunities share a threshold.

Sensitivity analysis is out of scope.

### Seed mechanism cards

These are hypotheses with leads, not facts.

| Mechanism | Instances | Measure or falsifier |
| --- | --- | --- |
| Relay avoidance via globally routable addressing | Starlink IPv6 peer sessions, edge content delivery, mesh networks | A matched same-family peer-versus-relay test shows no saving |
| Store-and-forward contact routing | Delay-tolerant networking, 3GPP Release 19 IoT over non-terrestrial networks with store-and-forward, self-organizing sensor meshes | Delivery before the deadline and energy per distinct delivered message |
| Standards chipset reuse | A Narrowband IoT non-terrestrial (NB-NTN) device certified once and deployed globally | Module price, energy per message and service availability per market |
| Ground-segment cost shift | Portable optical station versus fixed station; network-side complexity versus user terminal | Total cost per delivered unit at matched availability |
| Link-budget component gain | A detector, antenna or material designed with AI | Measured sensitivity traced to link margin, aperture or power, net of thermal drift, radiation, yield and integration penalties |

### Worked example of a sensor uplink opportunity

Synthetic and labeled as an example. Opportunity: a Bluetooth-class device to satellite beats the
best evidenced NB-NTN option for one 20-byte daily reading. Numeric thresholds are the
delivered-message rate within 24 hours, energy per delivered message and module cost. A
categorical threshold requires service terms in the target market. With a single 2024 vendor
release reporting uplink reception as the only evidence, the delivery operand is missing, so the
status is `unresolved`. The cheapest next test is an independent end-to-end delivery report with
its estimated reviewer hours. Until a source supplies NB-NTN values, the comparator operands are
missing too.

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

## Find the next experiment

From a detail open the mechanism, competing explanations, analogous systems and opportunity
queue. From a hypothesis drill back to the weakest assumption, matched failures and primary
observations. Preserve the originating investigation and date across domains. Apply access checks
before traversal, aggregation or model input. Never expose a hidden neighbor through counts.

Keep separate queues for high-impact uncertain ideas and evidence ready for a decision. Within a
fixed review budget, compare candidates on threshold margin, independent support, remaining
uncertainty and cost of the next test. Show tradeoffs and stable tie breaks. Reserve a declared
share for sparse signals. Popularity and repeated coverage cannot improve priority. Models may
suggest roles or counterexamples with input IDs and model version, as candidates only. The same
reviewed inputs must replay without inference.

## Forecast ledger

Each forecast is a reviewed file in `discovery/forecasts/`, tagged with one or more domains. It
records:

- the quantity or condition, threshold, direction and resolution date;
- the stated probability, between 0.01 and 0.99 so the log score stays finite;
- a forecast class and a reference probability for that class;
- the resolution criterion: a rule over a cited quantity or condition, the evidence class that can
  satisfy it, a grace period and the negative outcome;
- the linked opportunity or mechanism, and the author.

All of these fields are frozen with the forecast, so none can change after outcomes are known.

**Freeze.** A forecast is frozen when it is merged to the protected remote default branch. The
remote's recorded merge time and a signed tag per freeze batch are the witness. Admission requires
the merge to precede the resolution date, and the report shows each forecast's lead time. The CI
lint fetches the default branch history, fails closed when that history is missing, and refuses
any change to frozen fields relative to the first merged version, as well as any deleted or
replaced forecast or assessment. Outcome assessments are appended as separate records in the same
directory.

**Resolution.** A rule-based check applies the frozen criterion to cited evidence and returns
`confirmed`, `refuted` or `ambiguous`; the author does not grade their own forecast. No qualifying
evidence by the resolution date plus the grace period resolves to the frozen negative outcome,
normally `refuted`, so a failed "by date D" forecast is always scored. Only a genuinely ambiguous
outcome, where cited evidence exists but the rule cannot decide, stays unscored. Before its date
plus grace period a forecast is `open`.

**Scoring.** Every confirmed or refuted forecast receives a Brier score and a log score. Reports
group forecasts by class with a calibration table, because a pooled average across different base
rates rewards the wrong skill. The frozen reference forecast is scored the same way and shown
beside each class instead of as a skill ratio. The score report lists every frozen forecast, with
open and ambiguous ones by status and the unscored share next to the score.

## Backtest

Discovery advantage is claimed only against held-out history. Knowledge time in the evidence model
is the recording time, so a document imported today cannot show what was knowable earlier. The
backtest therefore uses a labeled publication-time replay that never mixes with knowledge-time
results.

1. **Corpus.** Use only sources approved for the backtest through source onboarding.
2. **Feasibility.** Draw at least 20 candidates across at least 3 cutoff years by outcome-blind
   sampling from a list dated before each cutoff, such as every satellite IoT entrant named in an
   approved source during a pre-cutoff window. Continue only if at least half can be evaluated
   from documents published before their cutoff. Exclude and count documents without a
   publication date.
3. **Pre-registration.** Before reading any outcome, register the success criteria for a
   later-supported lead and freeze the document versions as archived captures, both ranking
   methods, K and the evaluation horizons.
4. **Judging.** Use a judge independent of the selector and of both arms, or a pre-registered
   rule-based check. Without either, report the result as not independently judged.
5. **Comparison.** Compare constraint-gap ranking with a keyword watch at equal total reviewer
   minutes, counting mechanism authoring, alias preparation and profile setup for both arms.
6. **Metrics.** Report distinct later-supported leads in the top K, false leads, lead time and
   unresolved cases in the denominator.

An infeasible, unauthorized or unjudged backtest closes negative in the
[closed-research register](../impl/future-research.md). A synthetic success tests the method only.

## Record locations

| Record | Location | Durability |
| --- | --- | --- |
| Mechanism cards | `discovery/mechanisms/` | Git |
| Opportunity definitions | `discovery/opportunities/` | Git |
| Forecasts and outcome assessments | `discovery/forecasts/` | Git, witnessed by the protected remote |
| Computed gaps and statuses | `investigation` platform schema | Rebuilt from the files above and evidence |
| Backtest dossiers | `discovery/backtest/dossiers/` | Git |
