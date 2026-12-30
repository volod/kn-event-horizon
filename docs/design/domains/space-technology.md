# Current space technology

This page defines how KN describes present space technology, and how it stays correct while the technology
changes. It adds to the [space domain](space.md) and the
[mission engineering vocabulary](space-engineering.md).

## Knowledge layers

Owner-provided works and datasets show how the space domain is organized. They are often years old,
so they are a guide for structure and never the final source of a fact.

| Layer | Holds | Changes | Comes from |
| --- | --- | --- | --- |
| Structure | Schemes, classes, relations, expected attributes | Rarely, by review | Reference works, standards, experience with sources |
| Current facts | Products, versions, units, flights, prices, rates | Often, as dated records | Sources of the catalogue, each with a date |
| Milestones and maturity | What was proved, when, and on which version | With each event | Primary and independent sources |
| Leads | Where to look next | Daily | News, encyclopedias, older datasets |

Rules:

- A definition states no world fact. "Tower catch" is a concept. "This booster was caught" is a record.
- A value from an owner-provided dataset is a lead until a current source confirms it. It keeps the
  date of its dataset and never replaces a newer value.
- A fact that can change shows the date of its last confirmation. Without a current source it shows as
  not confirmed, not as true.
- A concept that the older works lack is added when a source or a product needs it. No list is closed.
- An older concept stays when practice moves on. History needs it.

## Schemes

The proposal set `domains/space/seeds/proposals/current_space_technology_v1/` adds six schemes. They
are local analyst vocabulary and stay `unverified`.

| Scheme | Question | Content that the 2011 reference lacks |
| --- | --- | --- |
| `space.launch_vehicle_design` | How is the vehicle built, recovered and reused? | Full reuse, tower and net catch, integrated upper stage and spacecraft, full-flow staged combustion, methane, hot staging, autonomous flight safety |
| `space.production_methods` | How is it developed and made? | Steel tank construction, automated welding, additive engine parts, series production of vehicles and satellites, iterative flight testing, block upgrades, manufacturing in space |
| `space.technology_tags` | Which current technology does it use? | Optical links, steered arrays, direct-to-device, onboard machine learning, orbital data centers, propellant transfer and depots, debris removal, lunar navigation, surface systems |
| `space.mission_models` | How is the mission or service organized? | Rideshare, refueled missions, broadband and proliferated constellations, commercial lunar delivery and stations, servicing as a service |
| `space.milestone_kinds` | What kind of proof is it? | Recovery apart from reflight, transfer inside one vehicle apart from transfer between two |
| `space.knowledge_roles` | What may a source be used for? | Structural reference, standard, register, first-party disclosure, independent record, survey, model, lead |

A product, program or mission can carry tags from all schemes. The ESA and NASA trees remain the
reference for technology areas, and the [crosswalk](space-engineering.md#cross-domain-links) links
the new tags to them and to other domains.

## Versions, units, tests and milestones

Current vehicles change from flight to flight. A family name is too coarse for a fact about them.

| Class | One object is | Example of use |
| --- | --- | --- |
| `DesignVersion` | A named version or block of a vehicle, engine, spacecraft model or product | Capacity, thrust and mass belong to a block |
| `VehicleUnit` | One physical stage or vehicle | Flights, recoveries, turnaround |
| `TestEvent` | A dated ground or flight test | Each objective has its own result |
| `TechnologyMilestone` | A dated proof of a technology or version | First transfer between two vehicles |
| `ProductionObservation` | A dated rate or capacity | Target, declared and counted rates stay apart |

| Area | Relations |
| --- | --- |
| Versions | `version_of`, `supersedes_version`, `built_to_version` |
| Units and tests | `flew_on`, `tests_item` |
| Proof | `demonstrates`, `achieved_at` |
| Dependence | `implements_technology`, `depends_on_technology` |
| Production | `produced_at`, `observes_production` |

A program or mission that depends on an unproved technology shows this. For example, a lander that
needs propellant from other flights depends on propellant transfer, and stays unproved in that
respect until a milestone with evidence exists.

## Rules for current vehicles

- Full reuse, partial reuse, recovery and reflight are four statements. A recovery does not prove a
  reflight, and a design goal proves neither.
- Payload capacity names the version, the orbit and the recovery method.
- A production target is never shown as an achieved rate.
- A flight has one overall result and a result per objective. "Success" alone loses the difference.
- A transfer of propellant inside one vehicle does not prove a transfer between two.
- A first demonstration of computing in orbit is not an operating data center.
- A proposed law or rule is shown with its stage. An adopted rule is shown with its effective date.

## Sources of current facts

Each candidate in the [source catalogue](../../impl/current/source-management.md) that an agent
registered for these pages has a `knowledge_role`. A `LEAD` shows where to look and never supports a
fact alone. A `PRIMARY` statement is `declared`. None of the sources is approved.

| Need | First choice | Second source |
| --- | --- | --- |
| Launches, vehicle units, landings | Launch Library 2. Its API has units with flight counts, and landings with their result | GCAT |
| Versions, performance, production | Pages of the manufacturer | FAA documents, NASA audits |
| Program state and dates | NASA program pages | NASA Office of Inspector General |
| Servicing, refueling, assembly | NASA ISAM State of Play, yearly | Pages of the operator |
| Small spacecraft products | NASA state-of-the-art report, yearly | Datasheets |
| Licences and rules | FCC, FAA, EU legislative procedure | Text of the rule |
| New subjects | SpaceNews and Wikipedia lists as leads | The primary source that they cite |

The landing types of Launch Library 2 have no value for a tower or net catch. The original value
stays in the evidence, and a review maps it to `space.launch_vehicle_design`.
