# Distributed Edge Domain Design

This page details the [distributed edge ELT](../spec.md#distributed-edge-elt) and
[distributed edge dashboards](../spec.md#distributed-edge-dashboards) capabilities. The domain ID is
`distedge`: SIGINT-related RF sensing and big data on distributed edge devices. The
[knowledge integrity rules](../spec.md#knowledge-integrity-rules) apply throughout.

## Scope and priorities

The domain gives technology, product, standard, research, spectrum-regulation, and market awareness
for two linked areas:

- **RF sensing.** Software-defined radios, wideband receivers, spectrum monitoring and
  direction-finding products, antennas and RF front ends, timing units, interface standards, and
  the research behind spectrum sensing and RF machine learning.
- **Edge data.** Edge compute nodes, data links, stream processing, publish-subscribe middleware,
  edge orchestration, federated learning, and data reduction on distributed devices.

EU, UK, Ukrainian, and Canadian actors come first. Other actors appear as benchmarks. Leading
questions are which products and platforms exist with which rated capabilities under stated
conditions, which spectrum allocations and export-control references apply in a market, and which
standards define interoperability.

## Domain boundary

KN is not a SIGINT, surveillance, or electronic-warfare system, and this domain does not change
that. KN:

- never captures, records, demodulates, or decodes radio signals, and never stores communications
  content;
- never stores emitter-level identifiers, emitter, sensor, or device locations, or tracks;
- never stores classified, leaked, or unlawfully obtained material, or operational procedures for
  interception, jamming, or evasion;
- never decides whether a transaction or a use is lawful, and never infers an export
  classification from technical parameters;
- stores datasets as metadata only, unless their licence permits copies and they contain no
  third-party communications.

The content-boundary proposal (`12_Content_Boundaries`) lists these refused classes (`CB01`-`CB07`)
and the allowed ones (`CB08`-`CB10`). Intake checks them as declared data through a general engine
rule, not a source special case, and refuses a matching record before staging with a stable reason.
Aggregate spectrum occupancy published by a regulator or researcher, per band, region, and period
with its method, is allowed as a cited observation. Live spectrum feeds, crowd-sourced sensor
networks with per-sensor data, station or licensee location registers, aircraft and vessel position
feeds, and leak archives are not source candidates.

## Classification axes

The proposals in `domains/distedge/seeds/proposals/` were authored by a coding agent at the owner's
request; no owner workbook exists. Every row is an unverified proposal until the reviewed import
classifies it.

| Axis | Proposal sheet | Use | Verification |
| --- | --- | --- | --- |
| Product classifier | `03_Product_Classifier` (35 nodes) | One primary class per hardware, software, or dataset product | Local; chips and modules owned by microelectronics are linked, not classified here |
| Frequency bands | `04_Frequency_Bands` (22) | Derived spectral facets from numeric ranges | ITU Radio Regulations Article 2 band numbers and IEEE Std 521-2019 letter bands; editions to verify |
| Technology tags | `05_Technology_Tags` (30, `DT.*`) | Many-to-many; research-topic tags describe publications and products only | Local |
| Application tags | `06_Application_Tags` (13, `DAPP.*`) | Many-to-many market segments; never a deployment or operation | Local |
| Service vocabulary | `07_Service_Vocabulary` (`DS01`-`DS10`) | Monitoring, test, platform, integration, and advisory services | Local |
| Interface standards | `08_Interface_Standards` (14) | Editions used as conformance targets | Metadata only; editions to verify |
| Ontology | `01_Entity_Ontology` (23 classes), `02_Relations` (30) | Entity classes and typed relations | Local |
| Attribute dictionary | `09_Attribute_Dictionary` (84 fields in 12 profiles) | Field IDs, units, required conditions; `M` required, `R` recommended | Local |
| Comparison profiles | `10_Comparison_Profiles` (`DC01`-`DC08`) | Matched-condition gates | Local |
| Content boundaries | `12_Content_Boundaries` (`CB01`-`CB10`) | Refused and allowed content classes | Local policy data |
| Examples | `11_Tagging_Examples` | Fixtures only | Not facts |

Codes use local prefixes (`DE.*`, `BAND.*`, `DT.*`, `DAPP.*`, `DS*`, `IF.*`) and are still
qualified by domain and scheme on import.

## Modeling rules

- **Product identity.** Hardware families, models, and parts are the shared
  [part and supply model](../spec.md#part-and-supply-model) classes. Identity requires the legal
  manufacturer and the exact model designation. An equipment-authorization grantee or a brand can
  differ from the manufacturer, and an authorization covers only its tested configuration.
- **Condition-bound RF observations.** Tuning range is per signal path, and an extended range with a
  degraded specification is kept apart. Instantaneous bandwidth needs its sample rate and converter
  mode. Noise figure needs its frequency and gain. Scan speed needs its resolution bandwidth, span,
  and detector. Bearing accuracy needs its test environment and stays labeled vendor-stated. An
  advertised TOPS figure is never ranked.
- **Frequency coverage.** A coverage value is a numeric range in hertz. ITU and IEEE band labels
  are derived tags with a declared edge rule, never the source value.
- **Spectrum allocations.** Each allocation keeps its jurisdiction, numeric range, service as
  written, primary or secondary status, footnotes, effective interval, and source table edition.
  Two jurisdictions' overlapping allocations stay separate, and a superseded table stays as
  history. Assignments, licensees, and station records are outside the domain.
- **Export-control references.** Control-list entries are policy evidence in the shared
  [target-market policy dimension](microelectronics.md#target-market-policy), by jurisdiction and
  version. A product links to an entry only through a cited manufacturer statement or authority
  ruling. A product without one shows unknown.
- **Edge software.** Projects and releases keep their licence, delivery semantics, and dated
  foundation maturity claims. Throughput and latency keep their benchmark harness, message size,
  durability setting, partitions, and hardware.
- **Signals.** Media, procurement notices, popularity counts, and research preprints are signals
  under [rule 8](../spec.md#knowledge-integrity-rules).

## Sources

The catalogue holds 35 candidate rows from `01_Data_Sources` with native IDs `E01`-`E35`, all
unverified. The first onboarding uses structured sources and the curated method:

| Order | Source | Why first |
| --- | --- | --- |
| 1 | CNCF landscape data (E03) | Structured project, licence, and maturity data for edge platforms |
| 2 | CEPT frequency information (E07) | Official European allocation tables by country and date |
| 3 | Curated vendor datasheet observations (E29) | Watchlist families (`05_Watchlist`) recorded with datasheet revision, page, table, and conditions |
| 4 | MLPerf Inference edge results (E01) | Published results with rounds, scenarios, divisions, and power boundaries; extends the microelectronics MLPerf parser once that group passes its audit |

Export-control lists (E25-E28) enter through the shared policy observations. Later candidates
include the ITU and national allocation tables (E08-E11), equipment authorization metadata (E12,
E13), standards catalogues (E14-E19), arXiv (E20), OpenAlex (E22), CORDIS (E23, the same parser as
microelectronics D04), and European Defence Fund summaries (E24). The watch topics `DW01`-`DW07`
(`04_Prospective_Signals`) become source and GDELT watch definitions after review; GDELT watches
stay technology and market queries.

## Cross-domain use

RF transceivers, data converters, FPGAs, RFSoC devices, and edge modules are microelectronics
parts, linked through the supply model. MLPerf Tiny results stay a microelectronics source and are
referenced, not collected twice. MLPerf Inference edge results are one collection shared by the
distedge candidate `E01` and the microelectronics candidate `D17`. Edge inference for robots
shares the measurement rules of the [AI and robotics domain](roboai.md). Satellite RF monitoring
and non-terrestrial network edge products link to the space domain.
