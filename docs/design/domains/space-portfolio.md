# Space portfolio and program data structures

This page defines the records behind the
[space programs capability](../spec.md#space-programs-and-product-portfolio). The
[space design](space.md#product-portfolio-and-programs) gives their meaning, content and sources. The
structures only add to the space model: no existing table, class, relation or identifier changes its
meaning.

## Overview

| Structure | Kind | One row is |
| --- | --- | --- |
| [`product`](#products) | Object | A product without a space table of its own |
| `interface_specification` | Object | One edition of an interface or standard |
| [`parameter_observations`](#product-specifications), shared | Observation | One stated specification of any item |
| [`portfolio_entry`](#portfolio-entries) | Observation | One statement that an item belongs to a category or domain |
| `interoperability_result` | Observation | One test result of one or two implementations |
| [`program`](#programs), extended | Object | A program with its end result |
| `program_participant` | Observation | One role of one organization in a program |
| `program_component` | Observation | One component, with one filling item if stated |
| `program_outcome` | Observation | One target or one achieved result |
| `program_dependency` | Observation | One dependency of a program or component |
| [`technology_request`](#requests-and-funding) | Object | One request |
| `technology_request_category` | Set | One category that a request needs |
| `funding_opportunity` | Object | One call, challenge or competition |
| `maturity_assessment`, extended | Observation | The existing row with an optional TRL |

The three kinds are those of the space contract:

- An **object** row projects the selected facts of one KN object. Its key is `kn_id`.
- A **set** row is one value of a repeated fact of an object.
- An **observation** row is one cited statement. It carries the shared fields: claim, missing
  reason, source, source version, evidence, assertion type, and observed and recorded times. Its key
  is a content key of a KN kind in the space range, over its content and provenance. The six new
  kinds are pinned with vectors before the first row is written.

Rules for every table:

- A `*_concept` column holds the ID of a concept in the named [scheme](#vocabulary). A new concept
  is a seed row. A closed list in this page is contract vocabulary, because KN's own logic depends
  on it.
- Text that the source prints stays beside the concept, so a wrong mapping can be corrected later.
- A value that the source does not give has a missing reason. It is never zero, empty or guessed.
- Amounts keep their original currency and basis. Partial dates keep their precision.
- One fact has one place. A link that has attributes is a table row, and a plain link is a
  [relation](#relations).

## Products

`product` has the entity class `space.ontology.Product`.

| Column | Type | Rule |
| --- | --- | --- |
| `name` | text | As the manufacturer states it |
| `manufacturer_kn_id` | KN ID | Fixed identity attribute |
| `model_or_mpn` | text | Native identifier, fixed identity attribute |
| `kind_concept` | concept of `product_kind` | Empty when no kind fits yet |
| `native_kind` | text | The kind or table heading that the source prints |
| `series` | text | A series is not a model. A row for a series says so in `is_series` |
| `is_series` | boolean | |
| `version` | text | Latest stated version or release |
| `lifecycle` | text | Latest observed, such as announced, available or discontinued |
| `product_uri` | URI | Public page of the product |

- **Identity.** Manufacturer and `model_or_mpn` identify a product. A product without a native
  identifier matches by manufacturer and name only after review. The version is not part of the
  identity, because many sources omit it. Statements about one version name it in their own row.
- **One class.** Two sources can call the same item a component and a product. One class with a kind
  concept lets them match as one object. The other classes stay available, and their objects can
  fill categories.
- **Other tables.** A launcher, spacecraft model, terminal, facility or service keeps its own table and
  never gets a second `product` object. A product that is also an orderable part can have a
  `manufacturer_parts` row under the same KN ID.

`interface_specification` has the new class `space.kb_extension.InterfaceSpecification` with `name`,
`edition`, `publisher_kn_id`, `subject_concept` (separation, telemetry, link, API and others),
`status_concept`, `published_on` and `public_uri`. Publisher, name and edition are its identity, so two
editions are two objects.

## Product specifications

Specifications use the shared `supply.parameter_observations` table and the shared
[attribute dictionary](../../impl/current/part-supply-model.md#attribute-dictionary-and-comparison).
They already give a typed value for any KN object: minimum, typical and maximum, original and
normalized unit, conditions, qualifier, raw text and evidence. A second table in the space schema
would repeat these rules.

The shared table gains two optional columns, for every domain:

| Column | Rule |
| --- | --- |
| `subject_version` | The version or revision that the reading applies to, as stated. Part of the row key |
| `missing_reason` | The reasons of evidence claims. A row has a value or a missing reason, never both |

**Where a value goes.** A specification with a column in the table of its object goes to that column,
for example the dry mass of a spacecraft model or the diameter of a launch vehicle. Launch capacity goes
to `launch_performance`. Everything else is a parameter. A field map lists each field of each product
source with exactly one target: a column, a parameter, or an exclusion with its reason. A source field
outside the map stops the mapping of that source as `schema_drift`.

**Space attributes.** `domains/space/contracts/attributes.yaml` extends the shared dictionary under
the owner `space`. A parameter that the shared dictionary already defines is used from there. A product
kind lists the attributes that are expected for it, so a page can show what is still unknown. An
attribute outside this list is still accepted. The first content is:

| Product kinds | Attributes beyond mass, dimensions, power, voltage and temperature range |
| --- | --- |
| Satellite platforms | Form factor, payload mass, peak power, pointing accuracy and knowledge, design life |
| Onboard computers | Processor, memory, storage, total ionizing dose, interfaces |
| Radios, modems, inter-satellite links and relay payloads | Band, frequency range, data rate, modulation, transmit power, sensitivity, link range, interfaces |
| Antennas, terminals and hubs | Band, gain, EIRP, G/T, steering type and range, orbit types, supported systems, mobility |
| Orbital gateways | Input and output links, supported waveforms, store capacity, data rate |
| Orbital boosters and transfer vehicles | Payload mass, delta-V, thrust, propellant |
| Payload adapters, separation systems and dispensers | Interface diameter, supported mass, separation speed, supported form factors |
| Attitude control parts | Angular momentum, torque, accuracy |
| Attitude and navigation sensors | Sensor type, accuracy per axis, update rate, field of view, bias stability |
| Launch vehicle versions | Stages, propellant and engine cycle per stage, engines per stage, thrust, propellant mass, payload mass per orbit and recovery method, reuse approach |
| Launch vehicle units | Flights, recoveries, shortest time between flights |
| Rocket engines | Cycle, propellant, thrust and specific impulse at sea level and in vacuum, chamber pressure, mass, restart capability |
| Refueling interfaces and depots | Fluid, capacity, transfer rate, pressure, storage time, compatible interface |
| Optical link terminals | Data rate, link range, aperture, wavelength, supported standard, pointing accuracy |
| Computing payloads | Processor type, computing rate with number format, power, memory, radiation test |
| Propulsion systems | Propellant, thrust, specific impulse, total impulse, propellant mass, restart capability |
| Solar arrays and cells | Power with illumination and temperature, beginning or end of life, efficiency, area, cell type |
| Batteries and power units | Chemistry, capacity, energy, depth of discharge, cycle life, regulated outputs |
| Sensor payloads | Sensor type, wavebands, spatial resolution, swath, accuracy, revisit |
| PNT receivers and timing | Constellations, signals, correction and authentication services, position accuracy, time accuracy, fix rate |
| Satellite IoT modules | Chipset, radio standards, bands, transmit power, sleep current, certifications |
| Software and APIs | Supported standards and versions, interfaces, deployment form, licence |

**Units.** The unit registry gains torque (`N.m`, `mN.m`), angular momentum (`N.m.s`, `mN.m.s`),
force (`N`, `mN`), specific impulse (`s`), total impulse (`N.s`), speed (`m/s`, `km/s`), absorbed
dose (`Gy`, `rad(Si)`, `krad(Si)`, so that a rad is not read as a radian), battery capacity (`mAh`,
`Ah` as charge), `dBW` as an exact offset of `dBm`, antenna gain (`dBi`), figure of merit (`dB/K`)
and `arcsec`. An arcsecond has no exact decimal value in degrees, so it is a quantity of its own and
is not compared with degrees.

**Date and version.** A value belongs to a [design version](space-technology.md#versions-units-tests-and-milestones)
and keeps the date of its source. A value from an older owner-provided dataset is a lead until a current
source confirms it.

**Rank.** A manufacturer datasheet ranks above a survey or catalogue. Both readings stay, and a
difference between them is visible. A value that a source repeats from a vendor is `declared`, never
`measured`.

## Portfolio entries

`portfolio_entry` places an item in a portfolio.

| Column | Type | Rule |
| --- | --- | --- |
| `portfolio_id` | concept scheme ID | A portfolio is a reviewed concept scheme |
| `placement_concept` | concept of that scheme | A category, or a domain when no category fits |
| `item_kn_id` | KN ID | An object of any class. Required |
| `offering_organization_kn_id` | KN ID | Optional, when it differs from the manufacturer |
| `state` | `proposed`, `confirmed` or `rejected` | |
| `rule_version` | text | The assignment rule that proposed the row, empty for a curated row |
| `valid_from`, `valid_to` | time | |

- An **assignment file** in `domains/space/curation/portfolio/` maps a product kind, or an object class
  with a condition, to a domain or category. It also states which categories each source covers. Applying
  it gives `proposed` rows with the assertion type `derived`. Light-class launch vehicles follow from
  `launch_performance`, never from a name.
- A **review** is a curated row that states `confirmed` or `rejected` with its reason. It wins over a
  proposal for the same item and place, also after a rebuild and a later rule version.

Three results are derived at read time and never stored, so they cannot become stale:

| Result | Rule |
| --- | --- |
| Open need | A category without a current `proposed` or `confirmed` entry. It lists the sources that cover the category and their last successful run |
| Unassigned product | A product without a current entry in a portfolio, with its kind and native kind |
| No longer listed | An entry whose item is absent from the latest complete snapshot of its source, with the last confirmed date |

`interoperability_result` has `interface_kn_id`, `implementation_kn_id`, `implementation_version`,
`counterpart_kn_id` and `counterpart_version` (empty for a test against the specification alone),
`basis` (`conformance` or `interoperability`), `test_reference`, `test_setup`, `conditions`,
`result` (`pass`, `partial`, `fail` or `inconclusive`) and `tested_on`. A test with several parties
gives one row per tested pair. A certification of the Open Geospatial Consortium is a `conformance`
row.

## Programs

`program` keeps its columns and gains `end_result`, `starts_on`, `ends_on`, `budget_amount`,
`budget_currency`, `budget_basis` (the financial bases of the space contract) and
`parent_program_kn_id`. A program without a native ID gets a curated ID that is unique for its
publisher.

| Table | Columns beyond the shared fields | One current row per |
| --- | --- | --- |
| `program_participant` | `program_kn_id`, `organization_kn_id`, `role_concept`, `status_concept` (potential, proposed, confirmed, withdrawn), `contribution`, `valid_from`, `valid_to` | Program, organization and role |
| `program_component` | `program_kn_id`, `component_key`, `ordinal`, `label`, `category_concept` (empty when no category fits), `item_kn_id` (empty while open), `item_version`, `status_concept` | Program, component and item |
| `program_outcome` | `program_kn_id`, `outcome_key`, `outcome_kind` (`end_result`, `acceptance_criterion` or `demonstrator`), `basis` (`target` or `achieved`), `statement`, `metric_concept`, `comparison` (`at_least`, `at_most`, `equals` or `between`), `value`, `value_high`, `unit`, `normalized_unit`, `conversion_rule`, `conditions`, `stated_on` | Program, outcome and basis |
| `program_dependency` | `program_kn_id`, `component_key` (empty for the whole program), `kind_concept`, `target_kn_id`, `target_component_key` (only when the target is a program), `statement`, `status_concept` | Program, component, kind and target |

- `component_key` and `outcome_key` are curated IDs that are stable inside their program. Editing a label
  keeps the key.
- A component with several candidate products has one row for each. It is open while no current row names
  an item.
- An interface that a component needs is a dependency with the interface as its target.
- `metric_concept`, `comparison` and a value go together. An outcome without a measure has none of them
  and a missing reason.
- An `achieved` row needs its own evidence, and its assertion type is never `derived`. KN never sets
  a target to achieved.
- A dependency on an unknown object or component is refused. A cycle is stored as stated and reported.

`maturity_assessment` gains `trl`, a whole number from 1 to 9 as the source states it. A row has a
stage, a TRL or both, and neither is derived from the other. A row with a TRL alone leaves `stage`
empty. The TRL is part of the row key.

## Requests and funding

`technology_request` has the new class `space.kb_extension.TechnologyRequest`.

| Column group | Columns |
| --- | --- |
| Identity | `native_request_id`, `title`, `requester_kn_id`, `addressee_kn_id`, `program_kn_id` (optional) |
| Need | `user_need`, `capability_gap`, `required_outcome`, `trl_start`, `trl_target` |
| Joint work | `partner_contribution`, `experiment`, `budget_amount`, `budget_currency`, `budget_basis`, `starts_on`, `ends_on` |
| Terms | `data_and_ip_terms`, `security_terms` |
| State | `status_concept`, `public_uri` |

`technology_request_category` holds `kn_id` and `category_concept` for each required category.

`funding_opportunity` has the existing class `space.kb_extension.Opportunity`, with `publisher_kn_id`,
`native_call_id`, `native_topic_id`, `title`, `instrument_concept`, `status_concept`, `opens_at`,
`closes_at`, `time_zone`, `budget_amount`, `budget_currency`, `eligibility`, `conditions` and
`public_uri`. Publisher, call and topic are its identity. A source that prints only a day keeps that
precision. The current content comes from the owner's document. No source collects calls.

## Relations

These relation types are new and use the shared relation assertions. Each has an inverse label and its
minimum evidence.

| Relation | From | To |
| --- | --- | --- |
| Implements interface | Product, Terminal, Launch Vehicle, Spacecraft Model | Interface Specification |
| Requires interface | Technology Request | Interface Specification |
| Answers request | Program, R&D Project | Technology Request |
| Supports | Opportunity | Technology Request, Program |
| Awarded under | Contract Award | Program |
| Carries payload | Spacecraft, Spacecraft Model | Product |
| Replaces | Product | Product |

Participation, components and dependencies have attributes, so they are table rows only. The existing
relation `manufactures` from an organization to a product gives the manufacturer.

## Vocabulary

| Scheme | First content |
| --- | --- |
| `portfolio_hsn` | The six domains as top concepts and their categories |
| `product_kind` | The kinds of the attribute table above, each below a general kind |
| `participant_role`, `participant_status` | Roles and states of the owner's document |
| `component_status`, `dependency_kind`, `dependency_status` | Open, candidate, selected, delivered; requires, uses result of, needs interface, needs approval; open, met |
| `outcome_metric` | Delay, data rate, handover time, recovery time, position error, time error, orbit insertion accuracy, preparation cycle, service quality |
| `interface_subject`, `interface_status` | Separation, telemetry, link, terminal, API, data product; draft, published, withdrawn |
| `request_status`, `funding_instrument`, `funding_status` | Draft, submitted, answered, closed; call, challenge, competition; announced, open, closed |

The metric of an outcome names the quantity type that its unit must have.

## Current rows and reads

One module, `kn.domains.space.portfolio`, answers every question about the current state. The dossier,
the marts and the coverage command use it or its view and do not repeat its rules.

- The current row of a source is its latest observation for the key in the tables above. A withdrawn
  claim and an ended validity remove it.
- When sources differ, the source with the higher rank is shown first, and the others stay visible
  as a conflict.
- Every read takes an as-of time.
- `kn space portfolio coverage` lists domains, categories, items, open needs and unassigned
  products, as text and JSON.

| Mart | Built from |
| --- | --- |
| `space_portfolio_coverage` | Portfolio scheme, current entries, open needs, unassigned products, current components |
| `space_product_specification` | Current parameters of the items in a portfolio, with expected attributes that are unknown |
| `space_program_status` | Programs, current participants, components, outcomes and dependencies |
| `space_program_pipeline` | Requests, funding opportunities and their relations |

Boundary: no ranking or selection of products, no computed TRL, no workflow state beyond the entry review,
and no order or budget control.
