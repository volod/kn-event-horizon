# Space mission engineering vocabulary

This page defines how KN describes a space mission as an engineered system. It adds concept schemes,
classes, relations and cross-domain links to the [space domain](space.md). It changes no existing
class, axis, relation or identifier. The rules for vocabulary are in the
[specification](../spec.md#ontology-and-taxonomy).

## Basis and rights

The structure follows the owner's private copy of *Space Mission Engineering: The New SMAD* (Wertz,
Everett and Puschell, editors, 2011, ISBN 9781881883159), called the reference book here, and general
domain knowledge.

- The book is `local-only`. Labels are common technical terms, and each definition is original wording.
  No text, table, figure or value of the book is in the repository. A row names a section and its printed
  page, so a reader with a copy can check it.
- The book is a guide for structure, not a dataset to import. It and its companion website are not
  catalogue sources.
- The book is from 2011. Launch vehicles, prices, organizations, standards, regulations and typical
  performance change, so KN takes none of them from it. Reuse, series production, optical links and
  many other subjects are missing. The [current space technology](space-technology.md) page adds
  them and defines the [knowledge layers](space-technology.md#knowledge-layers).

## Organization of the domain

The proposal set `domains/space/seeds/proposals/mission_engineering_v1/` holds eight independent schemes.
Each answers one question, and an object can have a concept from several of them.

| Scheme | Question | Top concepts |
| --- | --- | --- |
| `space.mission_architecture` | Which part of the mission is it, and for which community? | Subject, space segment, launch segment, orbit, communications architecture, ground segment, operations, user segment, mission concept, community |
| `space.spacecraft_subsystems` | Which subsystem of the spacecraft is it? | Propulsion, attitude control, orbit control, data handling, telemetry and command, power, structures and mechanisms, thermal control, cross-cutting specialty |
| `space.orbit_types` | Which orbit, and why? | Regime, specialized orbit, function, constellation pattern, maneuver |
| `space.mission_lifecycle` | When in the life of the mission? | Phase, review, assembly and test, launch operations, operations, end of mission |
| `space.payload_types` | What does the payload do? | Communications, navigation, observation, in-situ, demonstration, human spaceflight |
| `space.space_environment` | Which environment acts on it? | Solar activity, atmosphere, magnetic field, radiation, microgravity, debris, vacuum, thermal, launch |
| `space.engineering_measures` | Which budget or measure describes it? | Budget, performance, reliability, risk, cost, technology readiness |
| `space.organization_roles` | What does an organization do in the sector? | Government, intergovernmental body, industry, finance, knowledge, end user |

The ESA, NASA and EUSPA schemes stay the reference axes for products, technologies and markets. The new
schemes describe the mission around them. All eight are local analyst vocabulary: their origin is
`kb_extension`, they stay `unverified`, and they never appear as official.

## Classes and relations

| Class | Meaning | Kept apart from |
| --- | --- | --- |
| `SpaceObject` | A cataloged object such as debris, a rocket body or an unidentified object | `Spacecraft`, which keeps its own object |
| `MissionOrbit` | A planned or stated reference orbit | `OrbitalElementSet`, which is measured, and `OrbitalShell`, which is part of a constellation |
| `OnOrbitEvent` | A dated event after launch, such as an anomaly, breakup, maneuver or reentry | `Launch Event` |

Fourteen relations connect a mission to its spacecraft, orbit, launch, ground stations and organizations.
Each has one direction, an inverse label and a stated error to avoid.

| Area | Relations |
| --- | --- |
| Mission | `sponsors_mission`, `operates_mission`, `flies_spacecraft`, `supported_by_station` |
| Orbit | `targets_orbit`, `flies_in_orbit` |
| Launch | `uses_launch_vehicle`, `launched_from` |
| Spacecraft | `instance_of_model`, `contains_component` |
| Ground | `part_of_network` |
| Objects and events | `originates_from`, `created_by_event`, `affects_object` |

Classes and relations are vocabulary. The tables follow in
[space-mission-records](../../impl/plan.md#space-mission-records-optional).

## Cross-domain links

`domains/space/seeds/crosswalk.json` links the schemes to the older space axes and to other domains.
Each link has a reason. All links are `analyst_crosswalk`: they help a reader find related content and
never state that two concepts are equal.

| Target | Examples | What a link does not say |
| --- | --- | --- |
| ESA, NASA and service axes in `space` | Power subsystem to the ESA and NASA power areas | That the scopes are identical |
| `microelectronics` | Onboard computer to FPGA and processor technology; radiation to radiation hardening | That a device is space qualified |
| `gdelt` | Launch segment to the launch topic; regulator role to the regulation topic | That a media signal confirms a mission fact |
| `roboai`, `distedge` | Sensor fusion, edge computing, beamforming, delay-tolerant networks | Pending until [their vocabulary](../../impl/plan.md#domain-seed-import) is loaded |

A pending link is kept in the same file with its target sheet and code. A test checks that the target
exists in the proposal, and the link is not loaded.

## Use of the reference book

The table shows where each part of the book helps KN. A reader opens the named part instead of the whole
book. Numeric methods stay in the book.

| Book part | Use in KN | Current data comes from |
| --- | --- | --- |
| 1-6: process, communities, concept, requirements | Architecture, lifecycle and measures schemes | Owner documents, NASA and ECSS standards |
| 7: environment | Environment scheme | NOAA SWPC, OMNIWeb, IGRF, debris reports |
| 8-10: geometry, orbits, constellations | Orbit scheme, conditions of a coverage value | CelesTrak, GCAT, JPL Horizons |
| 11-13: cost, finance, law, reliability | Cost, risk and role concepts | Cited awards, treaties, launch records |
| 14, 18-22: spacecraft and subsystems | Subsystem scheme, expected attributes | [Product data sources](space.md#product-data-sources) |
| 15-17: payloads | Payload scheme, conditions of resolution and link values | CEOS table, datasheets |
| 23-25: manufacture, reliability, small spacecraft | Lifecycle and measures schemes | NEPP, radiation reports, SmallSat papers |
| 26-27: launch | Launch environment and operations concepts | Launch Library 2, GCAT, provider user guides |
| 28-29: ground and operations | Ground and operations concepts | CCSDS, network operators |
| 30: end of mission | End-of-mission concepts, disposal event | NASA and ESA debris reports, IADC |

The companion website of the book held design spreadsheets and reference tables. The site did not answer
on 2026-12-30. Its spreadsheets are single-user calculators with 2011 assumptions, and its tables of
vendors, launch vehicles and satellites are out of date. KN uses neither.

## Rules for engineering values

- A budget value names its phase, margin and method. A total without its margin is not comparable.
- Coverage, revisit and resolution need their geometry and conditions. KN stores the published value
  and never derives [service coverage](space.md#coverage-geography-and-pricing-rules) from an orbit.
- Launch reliability needs counts, period, vehicle configuration and the rule for success.
- A cost estimate keeps its method, base year, currency and range. It is never shown as a price.
- Technology readiness names its scale. NASA, ESA and ISO definitions differ.
- Regime limits differ between publishers. The altitude stays with the claim.

## Sources

The review of public pages on 2026-12-30 added 25 candidates to the
[source catalogue](../../impl/current/source-management.md). They are leads. Terms are not reviewed,
and none can run.

| Need | Candidates |
| --- | --- |
| Objects, launches and missions | GCAT, NSSDCA Master Catalog, UCS Satellite Database (history until 2023-05-01), Nanosats Database |
| Debris and end of mission | NASA Orbital Debris Program Office, ESA Space Environment Report, IADC documents |
| Standards and registries | CCSDS publications, SANA registry, ECSS standards, NASA technical standards |
| Reports and papers | NASA Technical Reports Server, SmallSat proceedings |
| Environment | OMNIWeb, DONKI, IGRF, SPENVIS |
| Parts and materials | ESA radiation test database, NASA NEPP, GSFC outgassing data |
| Trajectories and ground | JPL Horizons, NASA Near Space Network |
| Law, software and cost methods | UNOOSA treaties, NASA Software Catalog, NASA Cost Estimating Handbook |

Sources of current vehicles, programs and rules are on the
[current technology](space-technology.md#sources-of-current-facts) page.

First choice for review: GCAT, because it is current, has a CC BY 4.0 licence and covers objects, launches,
orbits and owners in one format. NTRS, the ESA environment report and the radiation reports follow.

Not used:

| Candidate | Reason |
| --- | --- |
| spacelaunchreport.com | The address now leads to an unrelated site |
| Companion website of the reference book | Offline, dated and without redistribution terms |
| escies.org | An outage page answered. The ESA radiation test database has its own address |

## Reference organizations

Sheet `11_Reference_Organizations` lists 30 public bodies with role codes: agencies, regulators,
intergovernmental bodies, standards bodies and societies. They are leads for
[identity decisions](../spec.md#object-identity), so the import creates no entity. Commercial
suppliers are not listed because such a list ages fast; they arrive with cited products.
