# kn.space.model

Version: 1.0.0

Digest: `9297a3d6f9df06b931a8b0f4fb8ca03a01777978cfb182dce71b7608f5f771b4`

Storage schema: `space`

## constellation

Constellation or fleet; planned, authorized and observed counts stay separate.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.constellation.kn_id | string | True | True | KN ID of the object |
| native_system_id | space.constellation.native_system_id | string | False | False | native_system_id |
| system_name | space.constellation.system_name | string | False | False | system_name |
| lifecycle | space.constellation.lifecycle | string | False | False | lifecycle |
| orbit_class | space.constellation.orbit_class | string | False | False | orbit_class |
| parent_program_kn_id | space.constellation.parent_program_kn_id | string | False | False | parent_program_kn_id |
| planned_count | space.constellation.planned_count | integer | False | False | planned_count |
| authorized_count | space.constellation.authorized_count | integer | False | False | authorized_count |
| observed_count | space.constellation.observed_count | integer | False | False | observed_count |
| projected_at | space.constellation.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.constellation.fact_digest | string | True | False | SHA-256 of selected fact versions |

## constellation_service_tag

Service tags of a constellation, one row per stated tag.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.constellation_service_tag.kn_id | string | True | True | KN ID of the object |
| service_tag | space.constellation_service_tag.service_tag | string | True | True | service_tag |
| projected_at | space.constellation_service_tag.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.constellation_service_tag.fact_digest | string | True | False | SHA-256 of selected fact versions |

## contract_award

Award, MoU or LoI; binding status stays explicit.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.contract_award.kn_id | string | True | True | KN ID of the object |
| title | space.contract_award.title | string | False | False | title |
| party_kn_id | space.contract_award.party_kn_id | string | False | False | party_kn_id |
| counterparty_kn_id | space.contract_award.counterparty_kn_id | string | False | False | counterparty_kn_id |
| stated_value | space.contract_award.stated_value | number | False | False | stated_value |
| currency | space.contract_award.currency | string | False | False | currency |
| financial_basis | space.contract_award.financial_basis | string | False | False | financial_basis |
| milestone | space.contract_award.milestone | string | False | False | milestone |
| status | space.contract_award.status | string | False | False | status |
| binding_status | space.contract_award.binding_status | string | False | False | binding_status |
| awarded_on | space.contract_award.awarded_on | string | False | False | awarded_on |
| projected_at | space.contract_award.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.contract_award.fact_digest | string | True | False | SHA-256 of selected fact versions |

## coverage_observation

Reported coverage or availability; never filled from visibility geometry.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| observation_id | space.coverage_observation.observation_id | string | True | True | observation_id |
| subject_kn_id | space.coverage_observation.subject_kn_id | string | True | False | subject_kn_id |
| geometry | space.coverage_observation.geometry | string | False | False | geometry |
| country | space.coverage_observation.country | string | False | False | country |
| coverage_kind | space.coverage_observation.coverage_kind | string | True | False | coverage_kind |
| availability_status | space.coverage_observation.availability_status | string | True | False | availability_status |
| source_method | space.coverage_observation.source_method | string | True | False | source_method |
| precision | space.coverage_observation.precision | integer | False | False | precision |
| valid_from | space.coverage_observation.valid_from | timestamp | False | False | valid_from |
| valid_to | space.coverage_observation.valid_to | timestamp | False | False | valid_to |
| claim_id | space.coverage_observation.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.coverage_observation.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.coverage_observation.source_id | string | True | False | source_id |
| source_version_id | space.coverage_observation.source_version_id | string | True | False | source_version_id |
| evidence_id | space.coverage_observation.evidence_id | string | True | False | evidence_id |
| assertion_type | space.coverage_observation.assertion_type | string | True | False | assertion_type |
| observed_at | space.coverage_observation.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.coverage_observation.recorded_at | timestamp | True | False | recorded_at |

## delivery_path_segment

One hop of a delivery path; a missing hop is an explicit gap row.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| segment_id | space.delivery_path_segment.segment_id | string | True | True | segment_id |
| path_id | space.delivery_path_segment.path_id | string | True | False | path_id |
| ordinal | space.delivery_path_segment.ordinal | integer | True | False | ordinal |
| from_role | space.delivery_path_segment.from_role | string | True | False | from_role |
| to_role | space.delivery_path_segment.to_role | string | True | False | to_role |
| direction | space.delivery_path_segment.direction | string | True | False | direction |
| protocol | space.delivery_path_segment.protocol | string | False | False | protocol |
| acknowledged | space.delivery_path_segment.acknowledged | boolean | False | False | acknowledged |
| delay_s | space.delivery_path_segment.delay_s | number | False | False | delay_s |
| gap | space.delivery_path_segment.gap | boolean | True | False | gap |
| claim_id | space.delivery_path_segment.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.delivery_path_segment.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.delivery_path_segment.source_id | string | True | False | source_id |
| source_version_id | space.delivery_path_segment.source_version_id | string | True | False | source_version_id |
| evidence_id | space.delivery_path_segment.evidence_id | string | True | False | evidence_id |
| assertion_type | space.delivery_path_segment.assertion_type | string | True | False | assertion_type |
| observed_at | space.delivery_path_segment.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.delivery_path_segment.recorded_at | timestamp | True | False | recorded_at |

## facility

Spaceport, pad, teleport, ground station or AIT facility.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.facility.kn_id | string | True | True | KN ID of the object |
| facility_class | space.facility.facility_class | string | False | False | facility_class |
| organization_kn_id | space.facility.organization_kn_id | string | False | False | organization_kn_id |
| country | space.facility.country | string | False | False | country |
| geometry | space.facility.geometry | string | False | False | geometry |
| geometry_precision | space.facility.geometry_precision | integer | False | False | geometry_precision |
| geometry_source | space.facility.geometry_source | string | False | False | geometry_source |
| lifecycle | space.facility.lifecycle | string | False | False | lifecycle |
| projected_at | space.facility.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.facility.fact_digest | string | True | False | SHA-256 of selected fact versions |

## launch_event

Launch event with planned and actual times in separate fields.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.launch_event.kn_id | string | True | True | KN ID of the object |
| native_event_id | space.launch_event.native_event_id | string | False | False | native_event_id |
| vehicle_kn_id | space.launch_event.vehicle_kn_id | string | False | False | vehicle_kn_id |
| provider_kn_id | space.launch_event.provider_kn_id | string | False | False | provider_kn_id |
| site_kn_id | space.launch_event.site_kn_id | string | False | False | site_kn_id |
| scheduled_time | space.launch_event.scheduled_time | timestamp | False | False | scheduled_time |
| scheduled_precision | space.launch_event.scheduled_precision | string | False | False | scheduled_precision |
| actual_time | space.launch_event.actual_time | timestamp | False | False | actual_time |
| actual_precision | space.launch_event.actual_precision | string | False | False | actual_precision |
| result | space.launch_event.result | string | False | False | result |
| mission_name | space.launch_event.mission_name | string | False | False | mission_name |
| last_observed | space.launch_event.last_observed | timestamp | False | False | last_observed |
| projected_at | space.launch_event.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.launch_event.fact_digest | string | True | False | SHA-256 of selected fact versions |

## launch_payload

Manifest entry; spacecraft identity stays empty until evidenced.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| payload_id | space.launch_payload.payload_id | string | True | True | payload_id |
| event_kn_id | space.launch_payload.event_kn_id | string | True | False | event_kn_id |
| spacecraft_kn_id | space.launch_payload.spacecraft_kn_id | string | False | False | spacecraft_kn_id |
| manifest_entry | space.launch_payload.manifest_entry | string | False | False | manifest_entry |
| relationship_status | space.launch_payload.relationship_status | string | True | False | relationship_status |
| claim_id | space.launch_payload.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.launch_payload.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.launch_payload.source_id | string | True | False | source_id |
| source_version_id | space.launch_payload.source_version_id | string | True | False | source_version_id |
| evidence_id | space.launch_payload.evidence_id | string | True | False | evidence_id |
| assertion_type | space.launch_payload.assertion_type | string | True | False | assertion_type |
| observed_at | space.launch_payload.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.launch_payload.recorded_at | timestamp | True | False | recorded_at |

## launch_performance

One payload-capacity observation per vehicle, orbit and recovery scenario.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| observation_id | space.launch_performance.observation_id | string | True | True | observation_id |
| vehicle_kn_id | space.launch_performance.vehicle_kn_id | string | True | False | vehicle_kn_id |
| target_orbit_class | space.launch_performance.target_orbit_class | string | True | False | target_orbit_class |
| altitude_m | space.launch_performance.altitude_m | number | False | False | altitude_m |
| perigee_m | space.launch_performance.perigee_m | number | False | False | perigee_m |
| apogee_m | space.launch_performance.apogee_m | number | False | False | apogee_m |
| inclination_deg | space.launch_performance.inclination_deg | number | False | False | inclination_deg |
| payload_capacity_kg | space.launch_performance.payload_capacity_kg | number | False | False | payload_capacity_kg |
| recovery_mode | space.launch_performance.recovery_mode | string | False | False | recovery_mode |
| conditions | space.launch_performance.conditions | string | False | False | conditions |
| documented_price | space.launch_performance.documented_price | number | False | False | documented_price |
| currency | space.launch_performance.currency | string | False | False | currency |
| qualifier | space.launch_performance.qualifier | string | False | False | qualifier |
| claim_id | space.launch_performance.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.launch_performance.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.launch_performance.source_id | string | True | False | source_id |
| source_version_id | space.launch_performance.source_version_id | string | True | False | source_version_id |
| evidence_id | space.launch_performance.evidence_id | string | True | False | evidence_id |
| assertion_type | space.launch_performance.assertion_type | string | True | False | assertion_type |
| observed_at | space.launch_performance.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.launch_performance.recorded_at | timestamp | True | False | recorded_at |

## launch_vehicle

Launch vehicle family or configuration.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.launch_vehicle.kn_id | string | True | True | KN ID of the object |
| family | space.launch_vehicle.family | string | False | False | family |
| variant | space.launch_vehicle.variant | string | False | False | variant |
| manufacturer_kn_id | space.launch_vehicle.manufacturer_kn_id | string | False | False | manufacturer_kn_id |
| provider_kn_id | space.launch_vehicle.provider_kn_id | string | False | False | provider_kn_id |
| status | space.launch_vehicle.status | string | False | False | status |
| stages | space.launch_vehicle.stages | integer | False | False | stages |
| reuse_capability | space.launch_vehicle.reuse_capability | string | False | False | reuse_capability |
| length_m | space.launch_vehicle.length_m | number | False | False | length_m |
| diameter_m | space.launch_vehicle.diameter_m | number | False | False | diameter_m |
| launch_mass_kg | space.launch_vehicle.launch_mass_kg | number | False | False | launch_mass_kg |
| fairing_diameter_m | space.launch_vehicle.fairing_diameter_m | number | False | False | fairing_diameter_m |
| fairing_height_m | space.launch_vehicle.fairing_height_m | number | False | False | fairing_height_m |
| first_launch | space.launch_vehicle.first_launch | string | False | False | first_launch |
| projected_at | space.launch_vehicle.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.launch_vehicle.fact_digest | string | True | False | SHA-256 of selected fact versions |

## maturity_assessment

Configuration-bound maturity; current and historical peak stay separate.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| assessment_id | space.maturity_assessment.assessment_id | string | True | True | assessment_id |
| subject_kn_id | space.maturity_assessment.subject_kn_id | string | True | False | subject_kn_id |
| configuration | space.maturity_assessment.configuration | string | True | False | configuration |
| stage | space.maturity_assessment.stage | string | True | False | stage |
| basis | space.maturity_assessment.basis | string | True | False | basis |
| assessed_on | space.maturity_assessment.assessed_on | string | True | False | assessed_on |
| claim_id | space.maturity_assessment.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.maturity_assessment.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.maturity_assessment.source_id | string | True | False | source_id |
| source_version_id | space.maturity_assessment.source_version_id | string | True | False | source_version_id |
| evidence_id | space.maturity_assessment.evidence_id | string | True | False | evidence_id |
| assertion_type | space.maturity_assessment.assertion_type | string | True | False | assertion_type |
| observed_at | space.maturity_assessment.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.maturity_assessment.recorded_at | timestamp | True | False | recorded_at |

## orbital_element_set

Append-only OMM element set; never an ephemeris or coverage.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| element_set_id | space.orbital_element_set.element_set_id | string | True | True | element_set_id |
| catalog_id | space.orbital_element_set.catalog_id | string | True | False | catalog_id |
| spacecraft_kn_id | space.orbital_element_set.spacecraft_kn_id | string | False | False | spacecraft_kn_id |
| epoch | space.orbital_element_set.epoch | timestamp | True | False | epoch |
| received_at | space.orbital_element_set.received_at | timestamp | True | False | received_at |
| mean_motion | space.orbital_element_set.mean_motion | number | False | False | mean_motion |
| eccentricity | space.orbital_element_set.eccentricity | number | False | False | eccentricity |
| inclination_deg | space.orbital_element_set.inclination_deg | number | False | False | inclination_deg |
| raan_deg | space.orbital_element_set.raan_deg | number | False | False | raan_deg |
| arg_perigee_deg | space.orbital_element_set.arg_perigee_deg | number | False | False | arg_perigee_deg |
| mean_anomaly_deg | space.orbital_element_set.mean_anomaly_deg | number | False | False | mean_anomaly_deg |
| frame | space.orbital_element_set.frame | string | True | False | frame |
| time_system | space.orbital_element_set.time_system | string | True | False | time_system |
| theory | space.orbital_element_set.theory | string | True | False | theory |
| claim_id | space.orbital_element_set.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.orbital_element_set.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.orbital_element_set.source_id | string | True | False | source_id |
| source_version_id | space.orbital_element_set.source_version_id | string | True | False | source_version_id |
| evidence_id | space.orbital_element_set.evidence_id | string | True | False | evidence_id |
| assertion_type | space.orbital_element_set.assertion_type | string | True | False | assertion_type |
| observed_at | space.orbital_element_set.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.orbital_element_set.recorded_at | timestamp | True | False | recorded_at |

## orbital_shell

Orbital shell of a constellation, with regulatory or deployed basis.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| shell_id | space.orbital_shell.shell_id | string | True | True | shell_id |
| constellation_kn_id | space.orbital_shell.constellation_kn_id | string | True | False | constellation_kn_id |
| native_shell_id | space.orbital_shell.native_shell_id | string | True | False | native_shell_id |
| altitude_m | space.orbital_shell.altitude_m | number | False | False | altitude_m |
| inclination_deg | space.orbital_shell.inclination_deg | number | False | False | inclination_deg |
| planned_planes | space.orbital_shell.planned_planes | integer | False | False | planned_planes |
| spacecraft_per_plane | space.orbital_shell.spacecraft_per_plane | integer | False | False | spacecraft_per_plane |
| basis | space.orbital_shell.basis | string | True | False | basis |
| valid_from | space.orbital_shell.valid_from | timestamp | False | False | valid_from |
| valid_to | space.orbital_shell.valid_to | timestamp | False | False | valid_to |
| claim_id | space.orbital_shell.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.orbital_shell.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.orbital_shell.source_id | string | True | False | source_id |
| source_version_id | space.orbital_shell.source_version_id | string | True | False | source_version_id |
| evidence_id | space.orbital_shell.evidence_id | string | True | False | evidence_id |
| assertion_type | space.orbital_shell.assertion_type | string | True | False | assertion_type |
| observed_at | space.orbital_shell.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.orbital_shell.recorded_at | timestamp | True | False | recorded_at |

## organization

Canonical space organization; SATCOM organizations stay a source snapshot.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.organization.kn_id | string | True | True | KN ID of the object |
| legal_name | space.organization.legal_name | string | False | False | legal_name |
| jurisdiction | space.organization.jurisdiction | string | False | False | jurisdiction |
| legal_id_scheme | space.organization.legal_id_scheme | string | False | False | legal_id_scheme |
| legal_id_value | space.organization.legal_id_value | string | False | False | legal_id_value |
| website | space.organization.website | string | False | False | website |
| lifecycle | space.organization.lifecycle | string | False | False | lifecycle |
| projected_at | space.organization.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.organization.fact_digest | string | True | False | SHA-256 of selected fact versions |

## organization_alias

Organization aliases accumulate; they never mint a second organization.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.organization_alias.kn_id | string | True | True | KN ID of the object |
| alias | space.organization_alias.alias | string | True | True | alias |
| projected_at | space.organization_alias.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.organization_alias.fact_digest | string | True | False | SHA-256 of selected fact versions |

## organization_role

Actor roles of a space organization.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.organization_role.kn_id | string | True | True | KN ID of the object |
| role | space.organization_role.role | string | True | True | role |
| projected_at | space.organization_role.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.organization_role.fact_digest | string | True | False | SHA-256 of selected fact versions |

## program

Program identity, distinct from constellation and service.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.program.kn_id | string | True | True | KN ID of the object |
| native_program_id | space.program.native_program_id | string | False | False | native_program_id |
| name | space.program.name | string | False | False | name |
| lifecycle | space.program.lifecycle | string | False | False | lifecycle |
| projected_at | space.program.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.program.fact_digest | string | True | False | SHA-256 of selected fact versions |

## regulatory_record

Filing or licence; never a deployed capability.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.regulatory_record.kn_id | string | True | True | KN ID of the object |
| administration | space.regulatory_record.administration | string | False | False | administration |
| filing_id | space.regulatory_record.filing_id | string | False | False | filing_id |
| holder_kn_id | space.regulatory_record.holder_kn_id | string | False | False | holder_kn_id |
| network | space.regulatory_record.network | string | False | False | network |
| category | space.regulatory_record.category | string | False | False | category |
| status | space.regulatory_record.status | string | False | False | status |
| recorded_on | space.regulatory_record.recorded_on | string | False | False | recorded_on |
| jurisdiction | space.regulatory_record.jurisdiction | string | False | False | jurisdiction |
| projected_at | space.regulatory_record.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.regulatory_record.fact_digest | string | True | False | SHA-256 of selected fact versions |

## service

Named service offer, distinct from constellation and program.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.service.kn_id | string | True | True | KN ID of the object |
| provider_kn_id | space.service.provider_kn_id | string | False | False | provider_kn_id |
| service_type | space.service.service_type | string | False | False | service_type |
| customer_class | space.service.customer_class | string | False | False | customer_class |
| mobility_class | space.service.mobility_class | string | False | False | mobility_class |
| named_offer | space.service.named_offer | string | False | False | named_offer |
| lifecycle | space.service.lifecycle | string | False | False | lifecycle |
| projected_at | space.service.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.service.fact_digest | string | True | False | SHA-256 of selected fact versions |

## service_constellation

Constellations that enable a service, one row per constellation.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.service_constellation.kn_id | string | True | True | KN ID of the object |
| constellation_kn_id | space.service_constellation.constellation_kn_id | string | True | True | constellation_kn_id |
| projected_at | space.service_constellation.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.service_constellation.fact_digest | string | True | False | SHA-256 of selected fact versions |

## service_metric

Contextual service metric with qualifier and conditions.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| metric_id | space.service_metric.metric_id | string | True | True | metric_id |
| subject_kn_id | space.service_metric.subject_kn_id | string | True | False | subject_kn_id |
| metric | space.service_metric.metric | string | True | False | metric |
| value_min | space.service_metric.value_min | number | False | False | value_min |
| value_typical | space.service_metric.value_typical | number | False | False | value_typical |
| value_max | space.service_metric.value_max | number | False | False | value_max |
| unit | space.service_metric.unit | string | False | False | unit |
| qualifier | space.service_metric.qualifier | string | False | False | qualifier |
| conditions | space.service_metric.conditions | string | False | False | conditions |
| geography | space.service_metric.geography | string | False | False | geography |
| valid_from | space.service_metric.valid_from | timestamp | False | False | valid_from |
| valid_to | space.service_metric.valid_to | timestamp | False | False | valid_to |
| claim_id | space.service_metric.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.service_metric.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.service_metric.source_id | string | True | False | source_id |
| source_version_id | space.service_metric.source_version_id | string | True | False | source_version_id |
| evidence_id | space.service_metric.evidence_id | string | True | False | evidence_id |
| assertion_type | space.service_metric.assertion_type | string | True | False | assertion_type |
| observed_at | space.service_metric.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.service_metric.recorded_at | timestamp | True | False | recorded_at |

## space_weather_alert

Issued watch, warning, alert or summary; never a system outage claim.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| alert_id | space.space_weather_alert.alert_id | string | True | True | alert_id |
| product | space.space_weather_alert.product | string | True | False | product |
| message_id | space.space_weather_alert.message_id | string | True | False | message_id |
| message_type | space.space_weather_alert.message_type | string | True | False | message_type |
| scale_level | space.space_weather_alert.scale_level | string | False | False | scale_level |
| issue_time | space.space_weather_alert.issue_time | timestamp | True | False | issue_time |
| valid_from | space.space_weather_alert.valid_from | timestamp | False | False | valid_from |
| valid_to | space.space_weather_alert.valid_to | timestamp | False | False | valid_to |
| message_text | space.space_weather_alert.message_text | string | False | False | message_text |
| claim_id | space.space_weather_alert.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.space_weather_alert.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.space_weather_alert.source_id | string | True | False | source_id |
| source_version_id | space.space_weather_alert.source_version_id | string | True | False | source_version_id |
| evidence_id | space.space_weather_alert.evidence_id | string | True | False | evidence_id |
| assertion_type | space.space_weather_alert.assertion_type | string | True | False | assertion_type |
| observed_at | space.space_weather_alert.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.space_weather_alert.recorded_at | timestamp | True | False | recorded_at |

## space_weather_observation

Issued space-weather index or scale; forecasts keep issue time.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| observation_id | space.space_weather_observation.observation_id | string | True | True | observation_id |
| product | space.space_weather_observation.product | string | True | False | product |
| index_or_scale | space.space_weather_observation.index_or_scale | string | True | False | index_or_scale |
| value_or_level | space.space_weather_observation.value_or_level | string | True | False | value_or_level |
| kind | space.space_weather_observation.kind | string | True | False | kind |
| issue_time | space.space_weather_observation.issue_time | timestamp | True | False | issue_time |
| valid_from | space.space_weather_observation.valid_from | timestamp | True | False | valid_from |
| valid_to | space.space_weather_observation.valid_to | timestamp | False | False | valid_to |
| claim_id | space.space_weather_observation.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.space_weather_observation.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.space_weather_observation.source_id | string | True | False | source_id |
| source_version_id | space.space_weather_observation.source_version_id | string | True | False | source_version_id |
| evidence_id | space.space_weather_observation.evidence_id | string | True | False | evidence_id |
| assertion_type | space.space_weather_observation.assertion_type | string | True | False | assertion_type |
| observed_at | space.space_weather_observation.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.space_weather_observation.recorded_at | timestamp | True | False | recorded_at |

## spacecraft

Individual spacecraft; cataloged and operational status stay separate.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.spacecraft.kn_id | string | True | True | KN ID of the object |
| model_kn_id | space.spacecraft.model_kn_id | string | False | False | model_kn_id |
| norad_id | space.spacecraft.norad_id | string | False | False | norad_id |
| cospar_id | space.spacecraft.cospar_id | string | False | False | cospar_id |
| launch_event_kn_id | space.spacecraft.launch_event_kn_id | string | False | False | launch_event_kn_id |
| catalog_status | space.spacecraft.catalog_status | string | False | False | catalog_status |
| operational_status | space.spacecraft.operational_status | string | False | False | operational_status |
| lifecycle | space.spacecraft.lifecycle | string | False | False | lifecycle |
| commissioning_date | space.spacecraft.commissioning_date | string | False | False | commissioning_date |
| decay_date | space.spacecraft.decay_date | string | False | False | decay_date |
| projected_at | space.spacecraft.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.spacecraft.fact_digest | string | True | False | SHA-256 of selected fact versions |

## spacecraft_identifier

Qualified spacecraft identifiers; COSPAR, NORAD and manufacturer IDs stay distinct.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.spacecraft_identifier.kn_id | string | True | True | KN ID of the object |
| scheme | space.spacecraft_identifier.scheme | string | True | True | scheme |
| value | space.spacecraft_identifier.value | string | True | True | value |
| projected_at | space.spacecraft_identifier.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.spacecraft_identifier.fact_digest | string | True | False | SHA-256 of selected fact versions |

## spacecraft_model

Spacecraft design; catalog identifiers belong to individual spacecraft.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.spacecraft_model.kn_id | string | True | True | KN ID of the object |
| name | space.spacecraft_model.name | string | False | False | name |
| manufacturer_kn_id | space.spacecraft_model.manufacturer_kn_id | string | False | False | manufacturer_kn_id |
| platform | space.spacecraft_model.platform | string | False | False | platform |
| dry_mass_kg | space.spacecraft_model.dry_mass_kg | number | False | False | dry_mass_kg |
| launch_mass_kg | space.spacecraft_model.launch_mass_kg | number | False | False | launch_mass_kg |
| dimensions | space.spacecraft_model.dimensions | string | False | False | dimensions |
| design_life_s | space.spacecraft_model.design_life_s | number | False | False | design_life_s |
| payload_type | space.spacecraft_model.payload_type | string | False | False | payload_type |
| throughput_basis | space.spacecraft_model.throughput_basis | string | False | False | throughput_basis |
| propulsion_type | space.spacecraft_model.propulsion_type | string | False | False | propulsion_type |
| projected_at | space.spacecraft_model.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.spacecraft_model.fact_digest | string | True | False | SHA-256 of selected fact versions |

## spacecraft_model_band

RF bands of a spacecraft model, one row per stated band.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.spacecraft_model_band.kn_id | string | True | True | KN ID of the object |
| rf_band | space.spacecraft_model_band.rf_band | string | True | True | rf_band |
| projected_at | space.spacecraft_model_band.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.spacecraft_model_band.fact_digest | string | True | False | SHA-256 of selected fact versions |

## system_band_assignment

One frequency assignment; the derived IEEE band fills exactly one matrix cell.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| assignment_id | space.system_band_assignment.assignment_id | string | True | True | assignment_id |
| system_kn_id | space.system_band_assignment.system_kn_id | string | True | False | system_kn_id |
| frequency_low_hz | space.system_band_assignment.frequency_low_hz | number | False | False | frequency_low_hz |
| frequency_high_hz | space.system_band_assignment.frequency_high_hz | number | False | False | frequency_high_hz |
| band_concept | space.system_band_assignment.band_concept | string | False | False | band_concept |
| medium | space.system_band_assignment.medium | string | True | False | medium |
| role | space.system_band_assignment.role | string | True | False | role |
| use_qualifier | space.system_band_assignment.use_qualifier | string | False | False | use_qualifier |
| status | space.system_band_assignment.status | string | True | False | status |
| basis | space.system_band_assignment.basis | string | True | False | basis |
| valid_from | space.system_band_assignment.valid_from | timestamp | False | False | valid_from |
| valid_to | space.system_band_assignment.valid_to | timestamp | False | False | valid_to |
| ieee_band | space.system_band_assignment.ieee_band | string | True | False | ieee_band |
| ieee_band_method | space.system_band_assignment.ieee_band_method | string | True | False | ieee_band_method |
| claim_id | space.system_band_assignment.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.system_band_assignment.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.system_band_assignment.source_id | string | True | False | source_id |
| source_version_id | space.system_band_assignment.source_version_id | string | True | False | source_version_id |
| evidence_id | space.system_band_assignment.evidence_id | string | True | False | evidence_id |
| assertion_type | space.system_band_assignment.assertion_type | string | True | False | assertion_type |
| observed_at | space.system_band_assignment.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.system_band_assignment.recorded_at | timestamp | True | False | recorded_at |

## tariff_observation

Tariff reading; recurring and one-time amounts stay in separate fields.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| observation_id | space.tariff_observation.observation_id | string | True | True | observation_id |
| plan_kn_id | space.tariff_observation.plan_kn_id | string | True | False | plan_kn_id |
| service_kn_id | space.tariff_observation.service_kn_id | string | True | False | service_kn_id |
| market | space.tariff_observation.market | string | True | False | market |
| customer_class | space.tariff_observation.customer_class | string | True | False | customer_class |
| currency | space.tariff_observation.currency | string | True | False | currency |
| recurring_amount | space.tariff_observation.recurring_amount | number | False | False | recurring_amount |
| recurring_cadence | space.tariff_observation.recurring_cadence | string | False | False | recurring_cadence |
| data_allowance | space.tariff_observation.data_allowance | string | False | False | data_allowance |
| fair_use_policy | space.tariff_observation.fair_use_policy | string | False | False | fair_use_policy |
| rate_limits | space.tariff_observation.rate_limits | string | False | False | rate_limits |
| priority_tier | space.tariff_observation.priority_tier | string | False | False | priority_tier |
| activation_cost | space.tariff_observation.activation_cost | number | False | False | activation_cost |
| equipment_cost | space.tariff_observation.equipment_cost | number | False | False | equipment_cost |
| tax_inclusion | space.tariff_observation.tax_inclusion | string | False | False | tax_inclusion |
| promotion | space.tariff_observation.promotion | string | False | False | promotion |
| term | space.tariff_observation.term | string | False | False | term |
| availability_conditions | space.tariff_observation.availability_conditions | string | False | False | availability_conditions |
| valid_from | space.tariff_observation.valid_from | timestamp | False | False | valid_from |
| valid_to | space.tariff_observation.valid_to | timestamp | False | False | valid_to |
| financial_basis | space.tariff_observation.financial_basis | string | False | False | financial_basis |
| claim_id | space.tariff_observation.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.tariff_observation.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.tariff_observation.source_id | string | True | False | source_id |
| source_version_id | space.tariff_observation.source_version_id | string | True | False | source_version_id |
| evidence_id | space.tariff_observation.evidence_id | string | True | False | evidence_id |
| assertion_type | space.tariff_observation.assertion_type | string | True | False | assertion_type |
| observed_at | space.tariff_observation.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.tariff_observation.recorded_at | timestamp | True | False | recorded_at |

## tariff_plan

Named tariff offer with immutable identity across price changes.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.tariff_plan.kn_id | string | True | True | KN ID of the object |
| service_kn_id | space.tariff_plan.service_kn_id | string | False | False | service_kn_id |
| named_offer | space.tariff_plan.named_offer | string | False | False | named_offer |
| projected_at | space.tariff_plan.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.tariff_plan.fact_digest | string | True | False | SHA-256 of selected fact versions |

## terminal_model

User terminal model; each mass keeps its basis.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.terminal_model.kn_id | string | True | True | KN ID of the object |
| model_or_mpn | space.terminal_model.model_or_mpn | string | False | False | model_or_mpn |
| manufacturer_kn_id | space.terminal_model.manufacturer_kn_id | string | False | False | manufacturer_kn_id |
| mobility | space.terminal_model.mobility | string | False | False | mobility |
| antenna_type | space.terminal_model.antenna_type | string | False | False | antenna_type |
| peak_power_w | space.terminal_model.peak_power_w | number | False | False | peak_power_w |
| typical_power_w | space.terminal_model.typical_power_w | number | False | False | typical_power_w |
| power_conditions | space.terminal_model.power_conditions | string | False | False | power_conditions |
| data_rates | space.terminal_model.data_rates | string | False | False | data_rates |
| dimensions | space.terminal_model.dimensions | string | False | False | dimensions |
| mass_kg | space.terminal_model.mass_kg | number | False | False | mass_kg |
| mass_basis | space.terminal_model.mass_basis | string | False | False | mass_basis |
| environment | space.terminal_model.environment | string | False | False | environment |
| lifecycle | space.terminal_model.lifecycle | string | False | False | lifecycle |
| projected_at | space.terminal_model.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.terminal_model.fact_digest | string | True | False | SHA-256 of selected fact versions |

## terminal_model_band

RF bands of a terminal model, one row per stated band.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.terminal_model_band.kn_id | string | True | True | KN ID of the object |
| rf_band | space.terminal_model_band.rf_band | string | True | True | rf_band |
| projected_at | space.terminal_model_band.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.terminal_model_band.fact_digest | string | True | False | SHA-256 of selected fact versions |

## terminal_model_system

Systems that a terminal model works with, one row per system.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | space.terminal_model_system.kn_id | string | True | True | KN ID of the object |
| system_kn_id | space.terminal_model_system.system_kn_id | string | True | True | system_kn_id |
| projected_at | space.terminal_model_system.projected_at | timestamp | True | False | UTC knowledge time |
| fact_digest | space.terminal_model_system.fact_digest | string | True | False | SHA-256 of selected fact versions |

## visibility_statistic

Geometric visibility over a market; never a coverage observation.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| statistic_id | space.visibility_statistic.statistic_id | string | True | True | statistic_id |
| system_kn_id | space.visibility_statistic.system_kn_id | string | True | False | system_kn_id |
| market | space.visibility_statistic.market | string | True | False | market |
| statistic_date | space.visibility_statistic.statistic_date | string | True | False | statistic_date |
| elevation_mask_deg | space.visibility_statistic.elevation_mask_deg | number | True | False | elevation_mask_deg |
| grid_spacing_deg | space.visibility_statistic.grid_spacing_deg | number | True | False | grid_spacing_deg |
| time_step_s | space.visibility_statistic.time_step_s | number | True | False | time_step_s |
| share_min | space.visibility_statistic.share_min | number | False | False | share_min |
| share_median | space.visibility_statistic.share_median | number | False | False | share_median |
| sats_min | space.visibility_statistic.sats_min | integer | False | False | sats_min |
| sats_median | space.visibility_statistic.sats_median | number | False | False | sats_median |
| sats_max | space.visibility_statistic.sats_max | integer | False | False | sats_max |
| element_set_epochs | space.visibility_statistic.element_set_epochs | string | False | False | element_set_epochs |
| element_set_count | space.visibility_statistic.element_set_count | integer | False | False | element_set_count |
| natural_earth_edition | space.visibility_statistic.natural_earth_edition | string | True | False | natural_earth_edition |
| method_version | space.visibility_statistic.method_version | string | True | False | method_version |
| claim_id | space.visibility_statistic.claim_id | string | False | False | Opening claim; engines check the KN claim key |
| missing_reason | space.visibility_statistic.missing_reason | string | False | False | Unknown is never stored as zero |
| source_id | space.visibility_statistic.source_id | string | True | False | source_id |
| source_version_id | space.visibility_statistic.source_version_id | string | True | False | source_version_id |
| evidence_id | space.visibility_statistic.evidence_id | string | True | False | evidence_id |
| assertion_type | space.visibility_statistic.assertion_type | string | True | False | assertion_type |
| observed_at | space.visibility_statistic.observed_at | timestamp | True | False | observed_at |
| recorded_at | space.visibility_statistic.recorded_at | timestamp | True | False | recorded_at |

## Contract metadata

All ODCS and KN metadata is retained in `contract.json`.
Reference definitions used for compilation are in `references.json`.
