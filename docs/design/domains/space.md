# Space Domain Design

This page details the [space ELT](../spec.md#space-elt) and
[space dashboards](../spec.md#space-dashboards) capabilities. The
[knowledge integrity rules](../spec.md#knowledge-integrity-rules) apply throughout.

## Pilot scope: global SATCOM awareness

The pilot gives public industrial and commercial awareness of satellite communications: past and
planned launch activity, spacecraft, operators, services, commercial availability, and prices.
The candidate operator and system families are Starlink, Eutelsat OneWeb, SES O3b mPOWER, and
Telesat Lightspeed. Being named as a candidate says nothing about operational status or coverage.
Other systems, such as Amazon's constellation, are added only as source access and scope permit.
The pilot also covers geometric visibility over reviewed markets and space weather awareness,
described in [visibility geometry](#visibility-geometry) and [space weather](#space-weather).

The pilot implements only the tables below. The full space dictionaries are still loaded. The
system must work with sparse evidence and clearly labeled unknowns. The map is a market and
geographic awareness tool, not a tracking system.

## Initial source dataset

The owner-provided `satcom_enriched_package` is a source dataset within space, not a separate
cosmos or SATCOM domain. Its 28 CSV tables preserve textual source IDs, claims, contextual
observations, finance and deployment bases, missing reasons and field dictionaries. The initial
source projection and immutable package archive are described in the
[current data-contract documentation](../../impl/current/data-contracts.md).

Source rows keep their own identity namespace and snapshot ID. Mapping them into the canonical
space tables below requires reviewed identity and ontology decisions; importing them does not
assert that a source spacecraft model is an individual spacecraft, a plan is a deployment, or
an opportunity is a verified contract. The workbook remains archived with its formulas and charts.

## Classification axes

The two converted proposal sets in `domains/space/seeds/proposals/` use three independent axes plus the
ontology. The [mission engineering vocabulary](space-engineering.md) and
[current space technology](space-technology.md) add 14 schemes, eight classes and 25 relations
beside them:

| Axis | Proposal sheet | Use | Verification |
| --- | --- | --- | --- |
| Product hierarchy | `03_ESA_GPT_Classifier` (44 nodes) | One primary path per product; secondary mappings allowed | ESA Generic Product Tree Issue 1 Rev 1. Nodes marked `OFFICIAL_SYSTEM` must be checked against ESA originals. `KB_NORMALIZED`, `KB_EXTENSION`, and `SERVICE_EXTENSION` nodes are analyst extensions. |
| Technology tags | `04_NASA_TX_Tags` (17 level-1 areas), `05_ESA_Tech_Tags` (26 domains, 107 subdomains) | Many-to-many | NASA 2024 Technology Taxonomy and ESA Technology Tree v4.1 (STM-277). Leaf technology groups are not included. |
| Application tags | `06_EUSPA_App_Tags` (16 segments) | Many-to-many downstream markets | EUSPA EU Space Market Report 2026 |
| Service types | `07_Service_Types` (S01-S17) | Independent service vocabulary, never forced into the product tree | Local vocabulary |
| Ontology | `01_Entity_Ontology` (21 classes), `02_Relations` (19 relations) | Entity classes and typed relations | Local; normalized on import |
| Examples | `08_Tagging_Examples` | Fixtures only | Not facts |

Seed import notes:

- The ESA GPT sheet has an empty `Parent node` column, so the hierarchy comes from the segment code
  and node code. The import adds structural root and parent links.
- Relations are stored in one canonical direction with an inverse label. The proposal mixes
  directions (for example `operates` and `operated_by`, `member_of_constellation` and
  `contains_spacecraft`).
- The pilot needs classes the ontology proposal lacks: tariff plan, tariff observation, coverage
  observation, service metric, orbital element set, orbital shell, and launch performance. They are
  added as reviewed `kb_extension` classes.

## Domain model

Every extension table has `entity_id uuid` as its primary key and a foreign key to the canonical
entity, unless stated otherwise. Every selected fact carries its claim provenance. When a price,
metric, or time depends on conditions, it becomes a contextual observation rather than an
overwritten attribute. `NULL` with a missing reason means unknown, never zero.

| Table | Minimum fields beyond shared fields |
| --- | --- |
| `organization` | Legal name, aliases (separate table), jurisdiction (ISO alpha-2 if known), legal identifier scheme and value, website; actor roles are classifications, lifecycle |
| `launch_vehicle` | Family, variant or configuration, manufacturer and provider as separate relations, status, stages, reuse capability, length, diameter, launch mass, fairing dimensions, first launch |
| `launch_performance` | Vehicle, target orbit class, altitude or perigee/apogee, inclination, payload capacity, recovery mode, conditions, documented price, claim; one observation per scenario |
| `launch_event` | Native event IDs, vehicle configuration, provider, site, scheduled time and precision, actual time and precision, result, mission name, last observed. Planned and actual stay separate. |
| `launch_payload` | Event, spacecraft or unresolved manifest entry, relationship status, claim; no invented spacecraft identity |
| `constellation` | System name, operator relation (temporal), service tags (separate table), lifecycle, orbit class, parent program, planned and authorized counts as dated claims separate from observed counts |
| `orbital_shell` | Constellation, native shell ID, altitude, inclination, planned planes, spacecraft per plane, regulatory or deployed basis, validity |
| `spacecraft_model` | Manufacturer relation, platform or bus, dry and launch mass, dimensions, design life, payload type, RF bands (separate table), throughput basis, propulsion type |
| `spacecraft` | Model (nullable), qualified identifiers, constellation membership as a relation, launch event, operator and owner relations, lifecycle, commissioning and decay dates where evidenced |
| `orbital_element_set` | Catalog identifier, spacecraft (nullable), epoch (UTC), received time, OMM numeric fields, frame, time system, theory; append-only and source-policy restricted |
| `facility` | Class (spaceport, pad, teleport, ground station, AIT), organization relation, country, optional public point `geometry(Point,4326)` with precision and source, lifecycle |
| `terminal_model` | Model or MPN, manufacturer, compatible systems (separate table), fixed or mobile, RF bands (separate table), antenna type, peak and typical power with conditions, data rates, dimensions, mass, environment, lifecycle |
| `service` | Provider relation, service type, enabling constellations (separate table), customer class, mobility class, named offer, lifecycle |
| `tariff_plan` | Named offer with immutable identity across price changes; service foreign key |
| `tariff_observation` | Plan, service, market country or region, customer class, original currency (ISO 4217), recurring amount and cadence, data allowance and fair-use policy, rate limits and priority, activation and equipment cost, tax inclusion, promotion and term, availability conditions, validity, claim |
| `service_metric` | Service, plan, or model; metric ID; min, typical, and max or percentile; value and unit; test or advertised conditions; geography; validity; claim |
| `coverage_observation` | Service or system, geometry or country, `coverage_kind`, `availability_status`, source method, precision, observation and validity times, claim; geometry nullable when unknown |
| `regulatory_record` | Administration, filing or licence ID, holder, network, category and exact status, date, jurisdiction; never a deployed capability |
| `program`, `contract_award` | Identity, parties and roles, stated value with currency and basis, milestone and status, binding status, date; MoU and LoI kept distinct |
| `delivery_path_segment` | Path ID, ordinal, from and to roles (device, access link, satellite payload, onboard store, inter-satellite link, gateway, network, destination), direction, protocol, acknowledged flag, delay, claim; a missing hop is an explicit gap row |
| `maturity_assessment` | Subject (component or whole path) and its configuration (model, revision, firmware); stage (simulation, bench, field, orbital demonstration, repeat operation); basis `current` or `historical_peak`; date; claim. Commercial service, independent replication, regulatory permission and scale stay separate questions. A failed replication supersedes `current` but never `historical_peak` |
| `visibility_statistic` | System, market, date, elevation mask, grid spacing and time step; share of time with at least one satellite above the mask (minimum and median over grid points); satellites in view (minimum, median and maximum); element-set epochs and count; Natural Earth edition; method version; missing reason when inputs are stale or absent. Derived lineage, never a claim of coverage |
| `space_weather_observation` | Product, index or scale (for example Kp, NOAA G, S and R scales, F10.7), value or level, `observed` or `forecast`, issue time, valid interval, source and evidence |
| `space_weather_alert` | Product and message ID, message type (watch, warning, alert, summary), scale level, issue time, valid interval, message text where terms permit, evidence |
| `system_band_assignment` | System; frequency range with unit where known; band concept from a reviewed scheme (ITU Radio Regulations nomenclature or IEEE Std 521-2019 letter bands); medium `radio` or `optical`; role (user terminal, gateway, direct-to-device, telemetry/tracking/command, inter-satellite link, positioning/navigation/timing); use qualifier such as `military`; status `used`, `planned` or `unconfirmed`; basis; validity; claim |

The band-by-role matrix has one row per role and one column per IEEE letter band, plus optical.
The column is the reviewed derived field `ieee_band`, owned by the space model with lineage. It
comes from the frequency range's center frequency when the range is known, so a range that
crosses a band edge lands in one column; otherwise the stated designation maps to its IEEE
letter band. Dossier profiles only reference this field. ITU nomenclature and the operator's own
designation are cell tags, never columns. A use qualifier filters the matrix and is never a
column. A cell shows the strongest status among its assignments.

Operating know-how, such as a configuration that changes a terminal's latency, is a
[topic investigation](../topic-investigations.md#track-know-how) record, not a space table.

Identity rules:

- COSPAR international designator and NORAD catalog number are distinct qualified identifiers, and
  neither is a manufacturer ID.
- Program, spacecraft model, physical spacecraft, constellation, and service are never conflated.
- Active, cataloged, and operational are different states. Operational status is never derived
  from orbit existence alone.
- Membership counts come from qualified spacecraft IDs as of a time, never from page headlines or
  duplicated entries.
- Orbit elements are neither an ephemeris nor coverage.

## Product portfolio and programs

This part extends the domain model for the
[space programs capability](../spec.md#space-programs-and-product-portfolio). The tables, axes and
classes above stay unchanged. Portfolio categories are one more independent axis beside them, and
every existing object class can fill a category or a program component.

### Portfolio and program records

The [data structures](space-portfolio.md) page defines every column, key, rule and read.

| Question | Records |
| --- | --- |
| Which products exist? | `product` for items without a space table of their own, beside launchers, spacecraft, terminals, facilities and services |
| What are their specifications? | The shared `parameter_observations` with space attributes, and the columns of the existing tables |
| Where do they belong? | `portfolio_entry`, proposed by rule or confirmed by review; open needs and unassigned products are derived |
| Do they work together? | `interface_specification`, `interoperability_result` |
| What do programs combine them into? | `program` with its end result, `program_participant`, `program_component`, `program_outcome`, `program_dependency` |
| What moves them forward? | `technology_request`, `funding_opportunity`, and relations to programs and awards |
| How mature are they? | `maturity_assessment` with an optional stated TRL |

Category, role, status, kind and metric are concepts of reviewed schemes, so new content extends them
without a contract change. A target and an achieved result are separate rows, and an achieved row needs
its own evidence.

### HSN open ecosystem

The owner-supplied `HSN_Open_Ecosystem_Summary_EN.pdf` (SHA-256
`6349961ac772b130f944e5198bed4b47f60500c60e0154afb8bee75461975887`) is the first source. Its
location comes from the environment, and its rows cite the document by page and section. The owner
permits its content in dashboards and exports. It gives this content:

| Portfolio domain | Categories |
| --- | --- |
| Space constellation of satellites | Light-class launch vehicles (up to 500 kg to low Earth orbit), launch complexes, orbital boosters, unified payload adapters, satellites |
| Space network | Orbital gateways between communication technologies, radio inter-satellite links, optical inter-satellite links, relay payloads, onboard computing, modular platforms |
| Terrestrial access | Modular antennas, modems, multi-constellation terminals, hubs and gateways, mobile and fixed satellite IoT nodes, integration with terrestrial networks |
| Positioning and time | PNT receivers, PNT software modules, fusion of GNSS, LEO signals and inertial data, accuracy and integrity assessment, network synchronization |
| Monitoring and data | Optical, radar and other sensor payloads, Earth observation and IoT data acquisition, onboard and ground processing, geospatial products and APIs |
| Management and compatibility | Multi-operator orchestration, routing, quality monitoring, cyber protection, service catalogue, reference implementations, automated compliance tests |

| Program | Components | Common end result |
| --- | --- | --- |
| Hybrid LEO network | Orbital gateway, inter-satellite relays, ground points, control | End-to-end data transfer with measured delay, speed, handover and failure recovery. Demonstrator: a real orbital route over several inter-satellite links |
| Access to multiple constellations | Terminal, hub, modems and antennas, operator adapters, testing | Providers can be changed with confirmed quality of service. Compatibility is agreed with operators |
| Joint PNT tool | Receiver, algorithms, time and orbit data sources, test stand | One positioning service for different platforms. LEO signal suitability and access rights are verified by experiment |
| Monitoring via HSN | Sensor sources, hybrid transport, processing, API | Proven delivery of an information product to users for infrastructure, environment and security |
| Light-class launch (up to 500 kg) | Light-class launch vehicle, unified payload adapter, launch complex, ground and flight tests | Satellites delivered to target low Earth orbits with specified accuracy and a predicted preparation cycle. Separation and telemetry interfaces are standardized. Demonstrator: a qualifying orbital launch |

The coordination routes load as technology requests, participants and funding opportunities: Canada
through IDEaS, DND and DRDC with potential partners Kepler, MDA Space, Telesat and universities; the
EU through industrial partners and Horizon Europe calls; and JATEC and ACT through a joint HSN group
and an Innovation Challenge. The joint PMO, program board, standards committee and joint laboratory
load as participant roles. The program and call pages that the document cites describe these ideas and
name no specific products, so they stay reference links on the rows and are not data sources.

Curation keeps the printed text of each row. The labels in these tables are readable English labels:
the document prints the sixth domain with the number 5, and the fifth program as "Operational
removal of light class". The owner confirmed "Light-class launch" as the display name of that
program.

## Coverage, geography, and pricing rules

- `coverage_kind` is mandatory: `provider_declared_geometric`, `provider_declared_commercial`,
  `regulatory_authorization`, `derived_model` (reserved for a future reviewed method), or
  `unknown`.
- `availability_status` is separately controlled: `available`, `restricted`, `planned`,
  `waitlist`, `unavailable`, or `unknown`. Regulatory records use their own status vocabulary.
- Market availability is never inferred from an orbit footprint or an ITU filing. No service-region
  polygons are generated from orbital elements. Visibility statistics describe geometry only and
  never populate `coverage_observation` or `availability_status`.
- A country polygon represents a reported market condition, not measured RF coverage, and is
  labeled so. When no authorized machine-readable geometry exists, the provider map link is kept.
- Geometry uses EPSG:4326 with type, range, and `ST_IsValid` checks. Repairs are audited and the
  original is kept. The antimeridian is handled. Simplified geometry for BI never replaces the
  original. Reference boundaries are versioned and licence-reviewed, and the neutral-boundary
  policy is documented.
- Tariff comparisons match customer class, country, tax basis, currency, billing interval,
  included equipment and allowance, and observation period. The original price is always stored.
  Optional FX conversion uses an approved reference rate with its date and source.
- Promotions and one-off hardware costs stay separate. Unlimited plans, fair-use limits, and
  priority tiers are distinct.
- A provider page without a price is a valid record of missing data, with a reason (login,
  country not offered, no advertised value, source blocked). An advertised rate is not a measured
  speed.
- Launcher capacities are compared only for the same destination orbit and recovery assumptions.

## Sources

Every source starts as a catalogue candidate from `01_Data_Sources` (37 rows). Each follows the
[onboarding workflow](../spec.md#source-management) and stays disabled until approved. The
schedules below are proposals to verify, not permissions.

| Source | Outputs | Proposed cadence | Gate notes |
| --- | --- | --- | --- |
| CelesTrak GP | Selected constellation GP records (OMM JSON): catalog ID, epoch, group membership candidates, snapshot counts | At most every 6 h per selected group, one request per update | Honor the usage policy. Use JSON, OMM, or CSV, not fixed-width TLE, for 6-digit catalog numbers. |
| Launch Library 2 | Agencies, launcher configurations, launch events, pads, manifests | Upcoming launches every 6 h; configurations daily to weekly | The free tier is rate limited (historically about 15 requests per hour); verify. The archive makes history a one-time fetch. |
| Natural Earth | Reference country polygons with edition | Manual, on new edition | Terms review; required for maps and visibility markets |
| NOAA SWPC | NOAA space weather scales (G, S, R) observed and three-day forecast, planetary K-index, F10.7, alerts, watches and warnings | Scales and indices hourly; alerts at most every 15 min; verify | Public JSON products; terms and rate review; product formats change, so pin the product list |
| Operator disclosures | Public system specs, plans, market availability, dated announcements per provider | Curated; daily to weekly checks only after review | Curated method. Terms usually forbid automated access to commercial sites, and pricing is often address-based, which is excluded. |
| Direct-to-device comparators | Cited service terms of declared NB-NTN and carrier direct-to-cell providers, published NB-NTN module prices | Curated; checks only after review | Curated method with the operator-disclosure schema; a declared, dated candidate set, never complete market coverage |
| Space-Track | Catalog identity and status corroboration | Daily if a lawful account is provided | Optional; account required |
| ESA DISCOS | Launcher and object metadata cross-check | Weekly | Optional; account and terms |
| UNOOSA register | State registration evidence (not ownership) | Monthly | Optional; document extraction |
| ITU Space Explorer | Network filing and status evidence (not deployment) | Weekly or manual export | Optional |
| HSN open ecosystem summary | Portfolio categories, programs, components, outcomes, technology requests and coordination routes | Manual, on a new edition | Owner-supplied document; export policy `permitted` by the [owner's decision](../../impl/records/0177-adhoc-space-portfolio-programs.md) |

Wider catalogue sources (Copernicus STAC, NASA CMR, TechPort, CORDIS, TED, USAspending,
SAM.gov, EPO OPS, SatNOGS) remain candidates. Commercial databases (Space Insider, Novaspace,
Seradata) and web-only references (Gunter's Space Page, Orbital Radar) stay catalogue entries
unless the owner provides a licence or approves an analyst workflow. Another 43 candidates are
listed with the [mission engineering vocabulary](space-engineering.md#sources) and
[current space technology](space-technology.md#sources-of-current-facts).

Live acceptance needs actual permitted samples for launches, catalog snapshots, and at least two
provider disclosure scopes. Synthetic records alone never pass it.

### Open product list

The categories, sources and leads on this page are the starting content, not a limit. A portfolio
domain accepts every present and future product that relates to it:

- A domain is the top concept of its categories, so a `portfolio_entry` can name a category or the
  domain itself. A product without a fitting category goes under the domain.
- Each refresh of a source adds the products that it did not have before. A product that a source
  stops listing stays in the portfolio with its last confirmed date.
- The product kind of the source proposes the domain and category. The entry shows as proposed until
  a review confirms it. A product whose domain is unclear waits in a visible list of unassigned
  products and is never dropped.
- A new category is a reviewed seed row below its domain. Existing entries keep their place until a
  review moves them. A new source follows the normal onboarding.
- A new attribute is a row of the space
  [attribute dictionary](space-portfolio.md#product-specifications). Until it exists, the original text
  stays in the evidence and the field map reports it.

### Product data sources

These sources fill the [portfolio categories](#hsn-open-ecosystem) with specific products. Each page
was opened on 2026-12-28 and names products with their manufacturer or provider, except where the notes
say otherwise. Terms and access limits still need review before any collection.

| Source | Products and fields | Portfolio domains | Access and notes |
| --- | --- | --- | --- |
| [Launch Library 2 configurations][ll2] | 534 launcher configurations with manufacturer, dimensions, mass, low Earth orbit capacity, cost and first flight | Space constellation of satellites | JSON API. Already onboarded by `space-source-launch-library`; light class is a filter on capacity |
| [NASA small spacecraft state of the art][soa], 2026 chapters | Platforms, [avionics][soa-av], [radios and antennas][soa-com], [separation systems and orbital transfer vehicles][soa-int], [ground systems][soa-gds], with manufacturer and typed fields such as mass, power, data rate, payload and heritage | Space constellation of satellites, space network, terrestrial access, monitoring and data | Free HTML tables and PDF, yearly. NASA does not verify the values, so a datasheet of the manufacturer ranks above them |
| [SatBase][satbase], the successor of SatCatalog | Satellite components with specifications and datasheets | Space constellation of satellites, space network, monitoring and data | Free search without an account; the API is in development |
| [CEOS instrument table][ceos] | Earth observation instruments with agency, waveband, resolution, swath, accuracy, missions and data access | Monitoring and data | HTML table, CC BY 4.0 with attribution |
| [Galileo receiver lists][gsc] of the European GNSS Service Centre | GNSS receivers and modules with manufacturer, model, segment and service channel | Positioning and time | HTML tables without numeric specifications; datasheets add them. Manufacturer data is not verified by EUSPA |
| [Telekom IoT hardware catalogue][dt] | Satellite IoT modules with chipset, certifications, transmit power, temperature range and form factor | Terrestrial access | HTML catalogue with datasheet links |
| [OGC certified products][ogc] | Geospatial software with provider, standard, version and certification date | Monitoring and data, management and compatibility | HTML list; also evidence for compliance tests |
| [ESA operations software][essr] | Mission control, simulation, link and navigation software | Management and compatibility | HTML list without specification fields; page last updated in 2023 |
| Manufacturer datasheets and product pages | Specific products that no list covers, starting with the leads below | All | Curated method, one cited page per product |

Leads for manufacturer datasheets, to verify during curation: VIAVI [STL-1400][stl] and other receivers
of low Earth orbit timing signals; Hughes, Kymeta and Intellian multi-orbit and low Earth orbit
terminals; Tesat, Mynaric and CACI optical inter-satellite terminals; and Kratos ground software and
modems. No open list was found for hubs, orbital gateways, launch complex equipment, multi-operator
orchestration, routing or cyber protection. These categories depend on datasheets and stay open needs
until one is curated.

Not used as sources for now:

| Candidate | Reason |
| --- | --- |
| satsearch | Product search needs a login |
| Eutelsat authorised antennas, GPS World receiver survey, FCC equipment authorization | The pages refused an automated request. Use needs a manual capture or an approved access path. The newest receiver survey found was from 2018 |
| WMO OSCAR/Space instruments | The rows are not in the page, and the interface documentation was empty |
| DIFI Consortium | A standard and its members, no product list |
| Small launcher survey 2025 (newspace.im) | The document text could not be read, so its content is unconfirmed |

## Analytical marts

| Mart (minimum grain) | Consumer |
| --- | --- |
| `satcom_constellation_snapshot` (system x date x source scope) | Counts and trends by operator, orbit, status; planned and observed separate |
| `satcom_service_comparison` (service x market x snapshot x customer class) | Advertised rate, latency, capacity with units, conditions, completeness, provenance |
| `satcom_tariff_history` (plan x market x observed date x applicability) | Recurring and upfront cost, currency, interval, terms; incomparable values filtered |
| `launch_vehicle_comparison` (variant x target orbit x condition) | Manufacturer, provider, performance, status, launch record |
| `launch_event_daily` (date x provider x family x result) | Counts and trends; planned and actual filters |
| `satcom_market_geo` (service x market or geometry x as-of x coverage kind) | Validated GeoJSON with source, validity, semantic category |
| `satcom_visibility_market` (system x market x date x mask) | Geometric visibility statistics with inputs and method version, labeled geometry |
| `space_weather_daily` (product x scale or index x date x observed or forecast) | Current and forecast levels, alerts and freshness |
| `space_portfolio_coverage` (portfolio x category x as-of) | Items and organizations per category, open needs, unassigned products, programs that use the category |
| `space_product_specification` (item x attribute x conditions x as-of) | Stated values with unit, conditions, version and source; expected attributes that are unknown |
| `space_program_status` (program x component or outcome x as-of) | Filled and open components, participants by status, targets and achieved results, budget |
| `space_program_pipeline` (technology request or funding opportunity x as-of) | Status, target TRL, deadlines, linked programs and work packages |
| `public_facilities_geo` (facility x observed time) | Optional map points with public precision |
| `data_freshness`, `run_quality`, `fact_evidence_lookup` | Last success, staleness, coverage, conflicts, evidence drill-down |

Dashboards:

1. **Global SATCOM Overview.** Known and planned counts, operator and system comparison, catalog
   trend, launch activity, freshness, and missing-data metrics. A space weather panel shows current
   NOAA scales, the three-day forecast with its issue time, and recent alerts.
2. **Service and Tariff Comparison.** Filters for country, customer segment, system, date, and
   currency. A sortable table of rates, stated latency and throughput, subscription and terminal
   costs, data caps, and evidence date. Incompatible conditions are never ranked together.
3. **Market Coverage and Availability.** Country and region polygons, with optional public facility
   points on a separate layer. An as-of filter, a legend for coverage kind and status, source
   tooltips, and distinct unknowns. Static time filtering suffices.
4. **Launchers, Launches and Satellite Models.** Configuration comparisons with orbit assumptions,
   launch history, and a spacecraft model table with cited evidence.
5. **Acquisition and Operations.** Source status, lag, run success and rejection, and the review
   queue. GDELT trends are added later.
6. **System Dossier.** One page per watched satellite system from the generic
   [object dossier](../object-dossiers.md) template, described in [system dossier](#system-dossier).
7. **Portfolio and Programs.** Portfolio categories by domain with items and open needs, programs with
   their end results, components and outcomes, and requests and funding by deadline. It links to one
   Program Dossier per watched program.

The map tile provider is chosen at deployment with lawful terms and attribution, and no secret
reaches the browser. A no-basemap fallback still shows polygons. Fixture acceptance never requires
a paid API key.

## System dossier

The public [SATCOM catalog reference](https://satcom.catalog.skylinker.io/) presents one dossier
per constellation system. It shows filed, authorized and on-orbit counts, shells, a band-by-role
matrix, vehicle versions, a launch-year grid, milestones, a 30-day change log, service
availability, orbit and visibility diagrams, space weather, explicit "not announced" labels and an
as-of date. It has no tariffs, comparisons, terminal specifications or per-field provenance.

KN covers the same ground with the space system profile of the generic
[object dossiers](../object-dossiers.md). The watch list
`domains/space/dossiers/constellation-watchlist.yaml` names about 25 systems, including
broadband, narrowband, IoT and direct-to-device systems. Each watched system resolves to one
constellation KN ID through reviewed identity decisions, and unresolved systems stay visible. Deep
service and tariff coverage stays with the four candidate families. Each field shows only what
approved sources populate, with citation drill-down on every value. A terminal-model profile
gives each terminal model its own dossier with specifications and applicable know-how.

| Dossier field | Populated by | Reach under the current source plan |
| --- | --- | --- |
| On-orbit count, launch-year grid | CelesTrak GP and Launch Library | Every system with a selected CelesTrak group and Launch Library records; the owner chooses the group list |
| Milestones | `launch_event`; `program` and `contract_award` from operator disclosures | Launches for every reached system; programs for disclosed families |
| Filed and authorized counts | `regulatory_record` from the optional regulatory registers | "Not loaded" until that source ships |
| Shells | `orbital_shell` from operator disclosures or regulatory records | Disclosed families |
| Band-by-role matrix | `system_band_assignment` from operator disclosures and regulatory records | Disclosed families |
| Vehicle and model versions | `spacecraft_model` from operator disclosures | Disclosed families |
| Service availability by market | `coverage_observation` from operator disclosures | Disclosed families |
| Visibility over each reviewed market | `visibility_statistic` from the visibility geometry method | Systems with current CelesTrak element sets and markets on the reviewed list; labeled "geometry, not service" |
| Space weather today and three-day forecast | `space_weather_observation` and `space_weather_alert` as a profile context series | Every dossier; one global series |
| 30-day change log | Evidence history for the fields above | Follows those fields |

Orbit diagrams and ascent charts would need stored ephemeris views and stay out of scope. Sellers
need a source outside the current scope.

Every bundle shows only fields backed by evidence permitted for its audience. Values derived from
the owner-private SATCOM package show as "restricted" in every bundle and appear only in CLI
briefs. A field with no permitted evidence shows "not loaded" or "restricted", never a blank or a
zero. Deployment status categories, such as on orbit, working and operational, are never summed.

## Visibility geometry

The owner-approved derived method answers "how many satellites of this system are above a usable
elevation over this market, and how often is at least one there?" It describes geometry only. It
says nothing about service, gateways, licences, capacity or availability, and every view labels it
"geometry, not service".

- **Markets.** A reviewed list at `domains/space/dossiers/visibility-markets.yaml` names each
  market by ISO 3166-1 alpha-2 code with its elevation mask (default 25 degrees) and grid spacing.
  Market geometry is the pinned Natural Earth edition.
- **Inputs.** The latest CelesTrak GP element set per satellite of a watched system, with an epoch
  no older than three days before the evaluated date. Older or missing element sets give the
  missing reason `stale_elements`, never an estimate.
- **Method.** SGP4 propagation through the `sgp4` package, added with its task under the
  dependency rules, at a fixed time step over one UTC day for every grid point inside the market.
  Positions are transient and never stored.
- **Output.** One `visibility_statistic` row per system, market, date and mask, carrying its inputs
  and method version as lineage. A new method version recomputes; old rows stay with their version.

The statistics never populate `coverage_observation`, never set `availability_status`, and never
rank systems by service. A dossier may show them beside reported service availability, each with
its own label.

## Space weather

Space weather affects satellite drag, radiation exposure, positioning and radio links, so analysts
want the issued conditions next to the systems they track. KN records what forecasters issue and
does not forecast.

- **Source.** NOAA Space Weather Prediction Center public products: the NOAA G, S and R scales
  observed and forecast for three days, the planetary K-index, F10.7 and alerts, watches and
  warnings. The source goes through onboarding like any other and stays disabled until approved.
- **Rules.** Every forecast keeps its issue time and valid interval and never overwrites an
  observation. A later forecast for the same interval is a new claim. Alerts keep their message
  type and level.
- **Impact.** An index or alert never implies that a specific system had an outage. A statement
  such as "severe geomagnetic storms increase drag on low orbits" is a cited know-how claim with
  its evidence class, linked to the affected systems by review.
- **Views.** The Global SATCOM Overview shows current scales, the forecast with its issue time and
  recent alerts. Every dossier shows the same series as a profile context series.

## SATCOM investigations

Link the seven dashboards to [topic investigations](../topic-investigations.md) by reviewed subject
ID. An investigation can span terminals, services, materials and research without duplicating the
catalog. The following profiles are planned. External links are leads for review only.

### Starlink equipment and operating decisions

Track terminal generations by model, revision, firmware, interfaces, power budget, mobility,
market and compatible service. Compare announced, orderable, delivered and field-tested status
separately. Watch manuals, release notes, support policies, carrier offers and authorized field
reports. Show what changed since the installed configuration and what would justify an upgrade.

Disambiguate direct-to-cell access through a partner carrier, a device-to-satellite radio link,
a peer application session without a relay, and the provider's internal route. Record endpoints,
direction, carrier, device class, supported traffic and evidence for each segment. Leave unseen
segments unknown. [Starlink address policy][ip] is a lead for addressing questions only.

The working hypothesis is the "relay avoidance" mechanism of
[constraint discovery](../constraint-discovery.md#seed-mechanism-cards). Default IPv4 access
sits behind carrier-grade NAT, so a peer session often falls back to a relay. A routable IPv6
prefix, once the router firewall permits it, can allow a direct peer session. The expected saving
is the relay detour only, because both ends still traverse the ground segment. Practitioner
write-ups are leads; matched paired tests decide.

Track such know-how as cited records: subject terminal model and firmware, action (for example
enabling a direct IPv6 peer path), affected quantity, reported effect, conditions and evidence
class. KN gathers what sources report and never runs or collects tests. When a source publishes
paired measurements, interpret them with the rules below. No endpoint addresses or account
identifiers enter a brief.

- Compare IPv4 and IPv6 within the same session mode, then peer and relay within one address
  family. Mark unreachable combinations explicitly. Record selected transport, session logs,
  relay region, terminal and router versions, plan, coarse geography, load and time window.
- Match endpoints, packet size, protocol and test duration. Alternate order across repeated
  windows. Report attempts, successes, loss, median and p95 RTT, jitter definition and spread
  across windows. Keep failures in the reachability denominator. Never impute a latency for loss.
  An attempt succeeds only when the connection is established and its deadline is met. Compare
  latency only on pairs where both arms succeeded, and report reachability per arm.
- Predeclare minimum pairs, acceptable loss, required improvement and replication windows.
  Compute paired savings as baseline minus candidate in milliseconds for each pair, and summarize
  them by the median of paired differences, never by subtracting arm medians. Report uncertainty and
  regressions. A faster peer session can justify testing peer mode. Neither ping nor an IPv6
  address establishes an internal shortcut, an inter-satellite hop or a guaranteed improvement.

For tariff decisions, compare staying, switching, pausing and resuming for a dated usage schedule.
Check eligibility, region, hardware, commitment, priority, roaming, caps, proration, billing
cutoff, effective date and reactivation conditions against applicable terms. Fix knowledge time at
the decision date and evaluate each charge period at its own
[valid time](../spec.md#selection-at-a-valid-time), so a known future price applies only from its
effective date. Show a calendar
with the next decision date and source expiry. Sum equipment, activation, recurring charges,
usage tiers, pause or change fees and applicable tax once over the same horizon. Explain each
line in original currency. Suppress ranking if tax basis, eligibility, currency or a required
charge is unresolved. Present a reviewed checklist with prerequisites, expected effect,
verification and reversal limits. Leave account actions to the subscriber.

### Emerging satellite input and output

Ask who can now send or receive what, with how much equipment, at what cost and reliability.
Trace sensor or handset, access link, satellite payload, onboard processing or storage, relay,
gateway and destination. Record direction, protocol, acknowledged delivery, return channel,
routing authority and delay per evidenced segment. Compare continuous paths separately from
store-and-forward delivery. A missing hop remains a gap.

| Lead | What to extract | What would change the decision |
| --- | --- | --- |
| [Astrolight portable optical station][optical] | Reported link distance, direction, aperture, acquisition, pointing, weather, useful data and setup crew | Repeated delivered volume per available pass against a fixed station, including failed acquisition, site and backhaul costs |
| [Hubble Network Bluetooth announcement][sensor] | Radio and firmware changes, transmit power, payload, satellite reception and receiver design | Independent end-to-end delivery rate, revisit delay, energy per delivered message, gateway requirements and service terms |
| AI-assisted materials or engineering | Candidate material, detector, antenna or optical design, model role, physical mechanism and conventional baseline | Fabricated sample, independent measurement, environmental qualification, manufacturability and integrated link benefit |
| Standards-based direct-to-device IoT (3GPP NB-NTN, carrier direct-to-cell) | Module cost, energy per delivered message, certification, service terms by market and delivery mode | Becomes the comparator once a source supplies dated values for the same message size and region |

Compare every frontier input or output claim with the best evidenced option in a declared, dated
candidate set of commercial standards-based paths for the same message size, latency target,
region and horizon. Record the selection rule and a coverage note, and never claim that the set
is complete. The curated direct-to-device comparator source supplies dated service terms and
module prices after its terms review and authorization. Until it loads, thresholds that need its
values stay unresolved.

Trace the enabling result from simulation through bench, field, orbital demonstration and
repeat operation. Record maturity per configuration, keeping the current stage and the historical
peak separate, per component and for the whole path. A failed replication lowers the current
stage only. Keep independent replication, regulatory permission, commercial service and scale
as separate questions. Do not infer earlier tests or general availability from a single milestone.

Follow papers, supplementary data, patents, standards, filings, mission reports, independent
trials and price lists. For an AI-designed detector, for example, connect a measured sensitivity
change at specified wavelength, bandwidth and noise to a link budget with stated losses.
Label any projected aperture reduction as modeled until measured. Seek thermal drift, radiation
damage, yield and integration penalties that could erase it. Track which cost moved from the
user to the satellite or network. Compare mass, power, specialist labor, setup time and total
cost per successfully delivered unit at matched range, availability, volume and time horizon.
Zero deliveries leave unit cost undefined. Show a missing denominator instead of a bargain.

### Decision cases

Use synthetic fixtures with pinned dates. These values are examples, never product claims.

| Input | Required answer |
| --- | --- |
| IPv4 relay 95 ms and IPv6 peer 35 ms only | 60 ms observed difference, address-family effect unresolved until a source separates it |
| Median of paired differences 2 ms in every eligible window, required saving 10 ms | 2 ms saving misses threshold even with adequate samples and loss |
| A new model announcement and a carrier messaging trial | Neither retail availability nor broadband terminal compatibility follows |
| Two cycles at 50 each versus two at 35 plus 40 activation, all else equal | Staying costs 100 versus 110. Unknown activation blocks ranking. A future price cannot change today's bill |
| One optical pass copied by three outlets | One origin, no replication or all-weather availability |
| Sensor packet received in orbit without destination receipt | Uplink reported, end-to-end delivery and return path unknown |
| Simulated gain followed by a failed bench replication | Preserve the simulation, reopen the component forecast and dependent cost case, leave unrelated tariffs unchanged |
| A price of 50 valid from January and a price of 60 valid from March, recorded in February | A February decision uses 50 and a March decision uses 60 |
| A February decision covering February and March under the same two prices | 110 for the two periods, not 100 |
| A March price whose effective date a later `correction` moves to April | A March decision uses the January price; an April decision uses the corrected price |
| IPv6 peer reaches 9 of 10 attempts and IPv4 relay 10 of 10, with paired differences on the 9 shared pairs | Latency compares the 9 shared pairs only; reachability is 90 versus 100 percent and is reported separately |
| Sensor uplink claim with no sourced NB-NTN comparator values | Comparator threshold unresolved; no ranking against the standards-based path |
| A practitioner write-up says a direct IPv6 peer path halved game latency on terminal model X | Know-how recorded for model X with its firmware, application and evidence class `practitioner_report`; effect reported, not measured; linked to relay avoidance |

[ll2]: https://ll.thespacedevs.com/2.3.0/launcher_configurations/
[soa]: https://www.nasa.gov/smallsat-institute/sst-soa
[soa-av]: https://www.nasa.gov/smallsat-institute/sst-soa/small-spacecraft-avionics
[soa-com]: https://www.nasa.gov/smallsat-institute/sst-soa/communications
[soa-int]: https://www.nasa.gov/smallsat-institute/sst-soa/integration-launch-and-deployment
[soa-gds]: https://www.nasa.gov/smallsat-institute/sst-soa/ground-data-systems-and-mission-operations
[satbase]: https://satbase.com/
[ceos]: https://database.eohandbook.com/database/instrumenttable.aspx
[gsc]: https://www.gsc-europa.eu/support-to-developers/galileo-compatible-devices
[dt]: https://hardware.iot.telekom.com/en/device/module/?skylo=true
[ogc]: https://portal.ogc.org/public_ogc/compliance/compliant.php
[essr]: https://essr.esa.int/project/esa-operations-software-products
[stl]: https://www.viavisolutions.com/en-us/node/123587
[ip]: https://starlink.com/sk/support/article/1192f3ef-2a17-31d9-261a-a59d215629f4
[optical]: https://astrolight.com/astrolights-suitcase-sized-alternative-to-large-optical-ground-stations-connects-to-a-satellite-2000-km-away/
[sensor]: https://www.prweb.com/releases/hubble-network-achieves-first-ever-bluetooth-connection-to-space-302134952.html
