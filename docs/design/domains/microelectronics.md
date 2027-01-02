# Microelectronics Domain Design

This page details the [microelectronics ELT](../spec.md#microelectronics-elt) and
[microelectronics dashboards](../spec.md#microelectronics-dashboards) capabilities.

## Scope and priorities

The domain covers global technology intelligence, with EU, UK, and Canadian actors first. US and
other vendors appear as benchmarks or documented exceptions. Research signals are never excluded
by geography alone. Prospective technology that could improve energy use and autonomy comes first,
with product baselines in parallel.

## Classification axes

From the proposals in `domains/microelectronics/seeds/proposals/`:

| Axis | Proposal sheet | Use | Verification |
| --- | --- | --- | --- |
| Product classifier | `03_Product_Classifier` (76 nodes) | One primary class per product. SoC, MEMS, SiP, material, and integration style are facets, not root classes. | OECD "Chips, nodes and wafers" Figure 9 backbone (`OECD_NODE`, with local codes, not official OECD codes) plus `KB_EXTENSION` and `KB_NON_CHIP` nodes |
| Technology chapters | `04_ECS_Technology` (8) | Many-to-many | ECS SRIA 2026 chapter tags |
| Technology tags | `05_Technology_Tags` (40, `T.*`) | Many-to-many; demonstrated versus claimed kept apart | Local; the ECS chapter mapping is an analyst mapping |
| Application tags | `06_Application_Tags` (12) | Many-to-many | ECS segments 3.1-3.6 plus local `APP.X*` |
| Service vocabulary | `07_Service_Vocabulary` (S01-S14) | Industrial services | Local; namespaced (collides with space and GDELT `S*`) |
| Ontology | `01_Entity_Ontology` (27 classes), `02_Relations` (29) | Entity classes and typed relations | Local |
| Attribute dictionary | `08_Attribute_Dictionary` (195 fields in 18 profiles) | Field IDs, canonical units, required conditions; `M` = required for comparison, `R` = recommended | Local field IDs. The IEC CDD, ECLASS, and JEDEC JEP30 references are not imported property IDs. |
| Observation schema | `09_Observation_Schema` | Fact-level provenance and condition sets | Local; reconciled with the core evidence model |
| Comparison profiles | `10_Comparison_Profiles` (C01-C07) | Matched-condition comparison gates | Local |
| Scouting rubric | `12_Scouting_Rubric` | Analyst policy with weights (energy 35, autonomy 20, maturity 20, access 15, integration 10); not a prediction | Local; editable policy data |
| Examples | `11_Tagging_Examples`, `13_Energy_Template` | Fixtures only; the energy template values are synthetic and its formulas are recorded, not evaluated | Not facts |

## Modeling rules

- Product family, product model, orderable MPN, die or chiplet, IP block, development kit, and
  module are distinct classes. Identity requires the legal manufacturer plus the exact MPN, with
  package and version where appropriate. Nothing merges on a family label. Family, model,
  manufacturer part, orderable variant, and supplier offer are the shared
  [part and supply model](../spec.md#part-and-supply-model) classes, matched through the
  [object identity](../spec.md#object-identity) profiles.
- Legal manufacturer, brand, design location, wafer fab, assembly site, final test site, parent
  ownership or control, and export classification are separate facts. Unknown stays unknown, and
  origin is never assumed from headquarters.
- Each observation keeps its raw value; normalized min, typical, and max; units with logged
  conversion; and a qualifier (measured, vendor typical, guaranteed limit, simulated, or analyst
  derived). It also keeps its condition set (rails, temperature, clock, mode, workload, precision,
  boundary, firmware or model hash), source and locator, and bitemporal times.
- Comparison happens only within a comparison group with matched conditions. TOPS alone is never
  ranked. Advertised peaks are never compared with measured results without a label. A record
  with unknown required fields is excluded from matched ranking but stays visible.
- Energy normalizes per task or inference, with duty cycle and battery boundary, and explicit
  units and conversion provenance.
- Imaging records resolution, ROI, bit depth, shutter, readout, and interface with FPS. FPGA records
  device, speed grade, utilization, post-route clock, constraints, and measurement method.

## Technology questions

An analyst asks which existing technologies could meet a need. The question is a reviewed
[investigation profile](../topic-investigations.md#frame-the-decision) and holds only data:

| Part | Content |
| --- | --- |
| Need | The outcome in the words of the analyst, with its use and environment |
| Functions | What a solution must do, as concepts of the product, technology and application vocabularies |
| Requirements | Quantities with unit, direction, threshold and conditions, or a required condition such as an available toolchain |
| Derived quantities | Formulas over cited operands, with unit checks |
| Maturity | The lowest accepted stage, and whether an orderable product is required |
| Candidate rule | Which classes, tags, dates and sources are searched |

The answer covers products, projects, publications and benchmark results together and keeps them
apart. For each candidate it shows which requirements are met, unmet or unresolved, under which
conditions, with which evidence, and which source could supply a missing value. Comparison follows
the [comparison rules](#modeling-rules). A question never adds code, schema or dashboard content,
and an answer is no prediction and no purchase recommendation.

## Target-market policy

An analyst selects a destination market and an as-of date to inspect published trade measures
alongside a technical comparison. Model countries such as Ukraine, the US, and Canada separately
from blocs such as the EU. Record dated bloc membership when applying a bloc measure to a member
market. Keep the issuing jurisdiction and authority separate from the destination: an export
control issued in one country can concern goods shipped to another.

One observation describes one published measure or revision and its stated scope. Capture the
instrument and provision, policy type, origin and destination scope, goods or classification
codes, stated conditions, effective interval, publication date, and evidence locator and fetch
time. Link a product only through a supported classification or other cited scope match.
Present the source wording and conditions. Missing coverage or a missing classification is
reported as unknown. A market observation describes a measure, without deciding a transaction.

Compute technical ranks before retrieving policy details. The market panel can show several
measures for one product. A product with zero matches keeps its technical score and position.
The source catalogue tracks official publications, permitted fetch methods, and coverage dates
by jurisdiction. Prior proposal flags about vendors remain unreviewed inputs.

The same dimension serves the [AI and robotics](roboai.md) and
[distributed edge](distedge.md) domains. Their products link to the shared measures through cited
classifications; neither domain adds a second policy model.

## Sources

The catalogue holds 65 candidate rows from `01_Data_Sources`, with original IDs (D, V, and C
series) kept. Many are web-only vendor or research pages, where permitted collection is uncertain.
The first wave uses only sources that need no account, no login and no page saved by the owner. The
terms of each one still decide whether and how it is used:

| Order | Source | Why first |
| --- | --- | --- |
| 1 | MLPerf Tiny results (D16) | Published results with versions, divisions, and measurement boundaries; anchors the benchmark layer |
| 2 | CORDIS projects (D04) | Official SPARQL queries; R&D projects, participants, funding |
| 3 | Publication metadata from Crossref (D15), with arXiv (D14) in reserve | Public interface; measured prototypes before they become products |
| 4 | Public pages and files of Bosch Sensortec (V17), Sensirion (V20) and NXP (V03, V13) | The agent can reach them, and the [coverage matrix](../../impl/current/part-supply-model.md#studied-channels) classifies their fields |
| 5 | Public pages and files of further watchlist manufacturers | Fill the product classes that the first manufacturers leave empty |
| 6 | Curated vendor datasheet observations | Values with conditions for the comparison profiles, recorded with datasheet revision, page, and table |

The [technology topics to follow](topic-watches.md) refine the proposed watches W01-W07
(`04_Prospective_Signals`) for periodic review of the first wave. GDELT adds media leads later under
its own approval.

The second wave needs access from the owner and waits until the owner accepts the MVP: the
distributor APIs (C01-C03, accounts and terms), STMicroelectronics and Infineon pages (saved by the
owner), and account-gated or script-rendered NXP content. Later candidates include OpenAlex (D12,
key), EPO OPS (D13, account), GLEIF (C07) and TED (C08). Each follows the same workflow.
