# AI and Robotics Domain Design

This page details the [AI and robotics ELT](../spec.md#ai-and-robotics-elt) and
[AI and robotics dashboards](../spec.md#ai-and-robotics-dashboards) capabilities. The domain ID is
`roboai`. The [knowledge integrity rules](../spec.md#knowledge-integrity-rules) apply throughout.

## Scope and priorities

The domain gives technology and market awareness of AI models and robots: who develops and makes
them, what they can do under stated conditions, how mature each claim is, which standards and legal
categories they cite, and how research, funding, and adoption move. EU, UK, Ukrainian, and Canadian
actors come first. Other actors appear as benchmarks. Research signals are never excluded by
geography alone.

Two questions lead: which AI model releases exist, with their access, licence, and lineage, and
which robots can be ordered today, with rated capabilities under their test conditions. Prospective
signals (generalist robot policies, humanoids, dexterous manipulation, efficient on-device models)
follow in parallel, kept apart from availability.

## Classification axes

The proposals in `domains/roboai/seeds/proposals/` were authored by a coding agent at the owner's
request; no owner workbook exists. Every row is an unverified proposal until the reviewed import
classifies it.

| Axis | Proposal sheet | Use | Verification |
| --- | --- | --- | --- |
| Robot classifier | `03_Robot_Classifier` (39 nodes) | One primary class per robot product. Collaboration, teleoperation, and autonomy are facets. | ISO 8373:2021 terms and IFR structure classes, paraphrased with local codes; components and software are `KB_EXTENSION` |
| AI system classifier | `04_AI_System_Classifier` (22 nodes) | One primary class per model or policy; open weights, edge footprint, and derivative status are facets | Local, with an OECD classification-framework reference |
| Technology tags | `05_Technology_Tags` (34, `RT.*`) | Many-to-many; demonstrated and claimed stay apart | Local |
| Application tags | `06_Application_Tags` (19, `RAPP.*`) | Many-to-many markets; never a deployment | Local, with IFR application areas noted |
| Service vocabulary | `07_Service_Vocabulary` (`RS01`-`RS12`) | Integration, robot-as-a-service, model API, compliance services | Local |
| Regulatory classes | `08_Regulatory_Classes` (21) | Cited legal categories by provision | EU AI Act (Regulation (EU) 2024/1689) and Machinery Regulation (EU) 2023/1230; official text to verify |
| Standard references | `09_Standard_References` (16) | Editions used as test conditions and conformity targets | Metadata only; editions to verify |
| Ontology | `01_Entity_Ontology` (25 classes), `02_Relations` (30) | Entity classes and typed relations | Local |
| Attribute dictionary | `10_Attribute_Dictionary` (80 fields in 11 profiles) | Field IDs, units, required conditions; `M` required, `R` recommended | Local |
| Comparison profiles | `11_Comparison_Profiles` (`RC01`-`RC08`) | Matched-condition gates | Local |
| Maturity ladder | `12_Maturity_Ladder` (`M0`-`M6`) | Evidence levels for availability claims | Local policy data |
| Examples | `13_Tagging_Examples` | Fixtures only | Not facts |

Seed import notes:

- Codes use local prefixes (`RB.*`, `AI.*`, `RT.*`, `RAPP.*`, `RS*`, `REG.*`, `STD.*`) and are still
  qualified by domain and scheme on import.
- `FACET*` and `AI.FACET*` nodes are facets, never primary classes. The import keeps them in their
  own scheme or flags them `needs_mapping`.
- `09_Standard_References` rows may become standard entities rather than concepts. That is an
  import decision, recorded with its reason.

## Modeling rules

- **Model identity.** An AI model release is identified by its developer, exact name, and version,
  plus the weights digest where weights are published. Quantized, distilled, merged, and fine-tuned
  copies are separate releases linked by a typed `derived_from` relation. A repository upload by
  another account is never a release by the named developer. Nothing merges on a family name.
- **Robot identity.** Robot families, models, and components are the shared
  [part and supply model](../spec.md#part-and-supply-model) classes. Identity requires the legal
  manufacturer and the exact model designation. A robot system is an integrator's configuration,
  never an individual installed unit. Chips, sensors, and power parts that the microelectronics
  domain owns are linked, not reclassified.
- **Condition-bound results.** A benchmark result keeps the benchmark version, harness version,
  prompting, decoding, tool use, and evaluator (self-reported or third-party). A robot policy result
  keeps the task suite version, embodiment, simulation or real hardware, trial count, and autonomy
  mode. A rated robot value keeps its test conditions, such as ISO 9283 load, speed, and temperature.
  A success rate without its trial count is excluded from ranking but stays visible.
- **Maturity.** Each availability claim carries a level from the maturity ladder: announcement,
  research result, recorded demonstration, independent demonstration, pilot, commercial
  availability, or fleet deployment. Only the last two count as available. A video never counts,
  and a demonstration without a stated autonomy mode records the mode as unknown.
- **Training compute and parameters.** Disclosed values and third-party estimates are different
  qualifiers of the same field. Both are kept, and neither is derived by KN.
- **Regulation.** Legal categories are cited text by provision with application dates from the
  Official Journal and its amending acts. An analyst classification is a reviewed claim, never a
  legal determination, and no category is inferred from a product class.
- **Signals.** Incident reports, preference leaderboards, popularity counts, and media are signals
  under [rule 8](../spec.md#knowledge-integrity-rules). An incident report is an allegation, never a
  finding of fault.

## Storage boundary

KN stores metadata, citations, links, and hashes. It never stores model weights, training data,
dataset episodes, robot telemetry, or the text of licensed standards. People appear only as
organization roles; no researcher or operator contact data is collected. No individual robot or
person is tracked.

## Sources

The catalogue holds 35 candidate rows from `01_Data_Sources` with native IDs `R01`-`R35`, all
unverified. The first onboarding uses structured sources and the curated method:

| Order | Source | Why first |
| --- | --- | --- |
| 1 | Epoch AI notable AI models (R01) | Published dataset with developers, dates, parameters, and compute qualifiers; anchors release identity |
| 2 | Hugging Face Hub metadata (R03) | Documented API for open releases, licences, and base-model lineage |
| 3 | Curated robot datasheet observations (R30) | Watchlist families (`05_Watchlist`) recorded with datasheet revision, page, table, and test conditions |

Later candidates include benchmark results (R02, R04), arXiv (R07), OpenAlex (R08), CORDIS (R11,
the same parser as microelectronics D04), EUR-Lex (R15, R16), ISO metadata (R18), IFR press
figures (R21), the ROS index (R24), and GLEIF (R31). Commercial investment databases (R35) and the
discontinued Papers with Code service (R34) are expected rejections unless their terms permit use.
The watch topics `RW01`-`RW07` (`04_Prospective_Signals`) become source and GDELT watch definitions
after review.

## Cross-domain use

Robot components and on-robot compute link to microelectronics parts. Space robots link to the space
domain. Edge inference results share the measurement rules of the
[distributed edge domain](distedge.md). The
[target-market policy dimension](microelectronics.md#target-market-policy) applies to robots and
components unchanged: selecting a market changes the cited policy detail only, never a technical
rank.
