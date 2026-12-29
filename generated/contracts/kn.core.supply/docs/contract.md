# kn.core.supply

Version: 1.0.0

Digest: `62e40857acc06a50dbd50106208f57cf9b0df92cd813e15ebf05f1e2f7884907`

Storage schema: `supply`

## compliance_declarations

Cited compliance declarations of a part; one declaration per row.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| declaration_id | supply.compliance_declarations.declaration_id | string | True | True | Key derived from the declaration and its source version |
| subject_kn_id | supply.compliance_declarations.subject_kn_id | string | True | False | Manufacturer part or orderable variant KN ID |
| jurisdiction | supply.compliance_declarations.jurisdiction | string | False | False | ISO 3166-1 alpha-2 code or EU the declaration applies in; null when not jurisdictional |
| rohs_status | compliance.rohs_status | string | False | False | compliance.rohs_status |
| rohs_directive | compliance.rohs_directive | string | False | False | Directive version such as 2011/65/EU with 2015/863. |
| reach_svhc | compliance.reach_svhc | string | False | False | SVHC status or substance list with the candidate-list date. |
| halogen_free | compliance.halogen_free | boolean | False | False | compliance.halogen_free |
| lead_free | compliance.lead_free | boolean | False | False | compliance.lead_free |
| conflict_minerals_report | compliance.conflict_minerals_report | string | False | False | Cited CMRT or report URI; the document itself is a link-and-hash reference. |
| material_declaration | compliance.material_declaration | string | False | False | compliance.material_declaration |
| observed_at | supply.compliance_declarations.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.compliance_declarations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.compliance_declarations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.compliance_declarations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.compliance_declarations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.compliance_declarations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## document_links

Cited links from a part, variant, model or organization to a document reference.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| link_id | supply.document_links.link_id | string | True | True | Key derived from the link and its source version |
| subject_kn_id | supply.document_links.subject_kn_id | string | True | False | KN ID of the object the document describes |
| document_kn_id | supply.document_links.document_kn_id | string | True | False | Document reference KN ID |
| observed_at | supply.document_links.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.document_links.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.document_links.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.document_links.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.document_links.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.document_links.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## document_references

Documents and notices as link-and-hash references; bytes only where the licence permits.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.document_references.kn_id | string | True | True | KN ID of the object |
| kind | document.kind | string | True | False | document.kind |
| uri | document.uri | string | True | False | document.uri |
| title | document.title | string | False | False | document.title |
| number | document.number | string | False | False | Publisher document number such as BST-BMI270-DS000. |
| revision | document.revision | string | False | False | document.revision |
| published_on | document.published_on | string | False | False | Partial ISO publication date |
| sha256 | document.sha256 | string | False | False | Computed by KN when the bytes are fetched under a permitting licence. |
| rights | document.rights | string | False | False | Copy permission and access condition, such as account required. |
| notice_id | notice.id | string | False | False | notice.id |
| notice_kind | notice.kind | string | False | False | notice.kind |
| notice_published_on | notice.published_on | string | False | False | Partial ISO notice date |
| notice_effective_on | notice.effective_on | string | False | False | Partial ISO effective date |
| projected_at | supply.document_references.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.document_references.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## leadtime_observations

Factory lead times of an offer: a time series.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| leadtime_id | supply.leadtime_observations.leadtime_id | string | True | True | Key derived from the lead time and its source version |
| offer_kn_id | supply.leadtime_observations.offer_kn_id | string | True | False | Supplier offer KN ID |
| factory_days | leadtime.factory_days | integer | True | False | Factory lead time in days |
| observed_at | leadtime.observed_at | timestamp | True | False | UTC time the lead time was observed |
| source_id | supply.leadtime_observations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.leadtime_observations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.leadtime_observations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.leadtime_observations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.leadtime_observations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## lifecycle_declarations

Declared lifecycle statuses: cited claims, separate from identity lifecycle.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| declaration_id | supply.lifecycle_declarations.declaration_id | string | True | True | Key derived from the declaration and its source version |
| subject_kn_id | supply.lifecycle_declarations.subject_kn_id | string | True | False | Manufacturer part or orderable variant KN ID |
| status | lifecycle.status | string | True | False | Cited claim of the declaring source; separate from identity lifecycle. Research, announced and sampling come from the attribute dictionary. |
| effective_date | lifecycle.effective_date | string | False | False | Partial ISO date the status takes effect |
| last_time_buy_date | lifecycle.last_time_buy_date | string | False | False | Partial ISO last-time-buy date |
| last_ship_date | lifecycle.last_ship_date | string | False | False | Partial ISO last-ship date |
| longevity_end_date | lifecycle.longevity_end_date | string | False | False | Partial ISO end of the longevity commitment |
| notice_kn_id | supply.lifecycle_declarations.notice_kn_id | string | False | False | Change or discontinuation notice document KN ID |
| observed_at | supply.lifecycle_declarations.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.lifecycle_declarations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.lifecycle_declarations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.lifecycle_declarations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.lifecycle_declarations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.lifecycle_declarations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## manufacturer_parts

Manufacturer parts: a legal manufacturer plus an exact MPN.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.manufacturer_parts.kn_id | string | True | True | KN ID of the object |
| manufacturer_kn_id | part.manufacturer | string | True | False | Legal manufacturer organization. |
| mpn | part.mpn | string | True | False | Exact MPN as published. |
| mpn_normalized | part.mpn_normalized | string | True | False | mpn-v1 normalization; derived, never published by a channel. |
| model_kn_id | part.model | string | False | False | Product model that the manufacturer part orders. |
| series | part.series | string | False | False | part.series |
| revision | part.revision | string | False | False | part.revision |
| package_code | part.package_code | string | False | False | part.package_code |
| packaging_suffix | part.packaging_suffix | string | False | False | Suffix seen on an MPN; identity profile hint, resolved to a variant. |
| gtin | part.gtin | string | False | False | part.gtin |
| description_short | part.description_short | string | False | False | part.description_short |
| description_long | part.description_long | string | False | False | part.description_long |
| description_language | part.description_language | string | False | False | BCP 47 tag of the description as delivered. |
| keywords | part.keywords | string | False | False | part.keywords |
| vendor_updated_at | part.vendor_updated_at | timestamp | False | False | part.vendor_updated_at |
| package_type | physical.package_type | string | False | False | physical.package_type |
| pin_count | physical.pin_count | integer | False | False | physical.pin_count |
| length | physical.length | number | False | False | physical.length |
| width | physical.width | number | False | False | physical.width |
| height | physical.height | number | False | False | physical.height |
| weight | physical.weight | number | False | False | physical.weight |
| msl | physical.msl | string | False | False | IPC/JEDEC J-STD-020 level. |
| peak_reflow_temp | physical.peak_reflow_temp | number | False | False | physical.peak_reflow_temp |
| peak_reflow_time | physical.peak_reflow_time | number | False | False | physical.peak_reflow_time |
| projected_at | supply.manufacturer_parts.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.manufacturer_parts.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## media_references

Product images and diagrams as link-and-hash references.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| media_id | supply.media_references.media_id | string | True | True | Key derived from the media reference and its source version |
| subject_kn_id | supply.media_references.subject_kn_id | string | True | False | KN ID of the object the media shows |
| kind | media.kind | string | True | False | media.kind |
| uri | media.uri | string | True | False | media.uri |
| sha256 | media.sha256 | string | False | False | media.sha256 |
| credit | media.credit | string | False | False | Credit text and link that a licence requires to be shown. |
| observed_at | supply.media_references.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.media_references.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.media_references.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.media_references.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.media_references.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.media_references.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## orderable_variants

Orderable variants: one packaging or ordering suffix of a manufacturer part.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.orderable_variants.kn_id | string | True | True | KN ID of the object |
| part_kn_id | variant.part | string | True | False | variant.part |
| ordering_suffix | variant.ordering_suffix | string | False | False | variant.ordering_suffix |
| manufacturer_code | variant.manufacturer_code | string | False | False | Manufacturer item number of an orderable variant, such as an NXP 12NC or a Bosch sales part number. |
| gtin | variant.gtin | string | False | False | variant.gtin |
| packaging | variant.packaging | string | False | False | Manufacturer packaging type such as tape and reel or tray. |
| standard_pack_quantity | variant.standard_pack_quantity | integer | False | False | variant.standard_pack_quantity |
| minimum_order_quantity | variant.minimum_order_quantity | integer | False | False | variant.minimum_order_quantity |
| order_multiple | variant.order_multiple | integer | False | False | variant.order_multiple |
| projected_at | supply.orderable_variants.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.orderable_variants.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## organization_aliases

Other published names of an organization; never an identity key.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.organization_aliases.kn_id | string | True | True | Organization KN ID |
| alias | organization.alias | string | True | True | Alternative spelling or channel-native display name. |
| projected_at | supply.organization_aliases.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.organization_aliases.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## organization_brands

Brands an organization owns; a brand is never a legal manufacturer.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.organization_brands.kn_id | string | True | True | Brand owner KN ID |
| brand | organization.brand | string | True | True | Brand owned by the organization; a brand is never a legal manufacturer. |
| projected_at | supply.organization_brands.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.organization_brands.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## organization_control

Cited parent or control relations between organizations; never inferred from names.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| control_id | supply.organization_control.control_id | string | True | True | Key derived from the relation content and its source version |
| subject_kn_id | supply.organization_control.subject_kn_id | string | True | False | Controlled organization KN ID |
| parent_kn_id | organization.parent | string | True | False | Parent or controlling organization with control type and as-of date. |
| control_type | supply.organization_control.control_type | string | True | False | Kind of control the source declares |
| as_of | supply.organization_control.as_of | string | False | False | Partial ISO date the control was stated for |
| observed_at | supply.organization_control.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.organization_control.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.organization_control.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.organization_control.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.organization_control.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.organization_control.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## organization_roles

Selected supply roles of an organization.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.organization_roles.kn_id | string | True | True | Organization KN ID |
| role | organization.role | string | True | True | organization.role |
| projected_at | supply.organization_roles.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.organization_roles.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## organization_tax_ids

Tax or VAT identifiers of an organization, each per jurisdiction.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.organization_tax_ids.kn_id | string | True | True | Organization KN ID |
| jurisdiction | supply.organization_tax_ids.jurisdiction | string | True | True | ISO 3166-1 alpha-2 code or EU of the issuing jurisdiction |
| tax_id | organization.tax_id | string | True | True | organization.tax_id |
| projected_at | supply.organization_tax_ids.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.organization_tax_ids.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## organizations

Organizations in any supply role, as selected from claims.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.organizations.kn_id | string | True | True | KN ID of the object |
| name | organization.name | string | False | False | Legal name as registered. |
| lei | organization.lei | string | False | False | organization.lei |
| website | organization.website | string | False | False | organization.website |
| domain | organization.domain | string | False | False | Registrable domain derived from the website; identity profile key. |
| country | organization.country | string | False | False | Legal seat; never a production origin. |
| projected_at | supply.organizations.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.organizations.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## parameter_observations

Technical parameters keyed by the attribute dictionary, with unit and condition set.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| observation_id | supply.parameter_observations.observation_id | string | True | True | Key derived from the observation and its source version |
| subject_kn_id | supply.parameter_observations.subject_kn_id | string | True | False | Manufacturer part, orderable variant or product model KN ID |
| field_id | parameter.field_id | string | True | False | Attribute dictionary parameter ID |
| native_name | parameter.native_name | string | False | False | Channel-native attribute label, kept for crosswalk review. |
| native_code | parameter.native_code | string | False | False | parameter.native_code |
| raw_value | parameter.raw_value | string | True | False | Value text exactly as published. |
| unit | parameter.unit | string | False | False | Unit symbol exactly as published. |
| value_min | parameter.min | number | False | False | Expressed in parameter.normalized_unit. |
| value_typ | parameter.typ | number | False | False | Expressed in parameter.normalized_unit. |
| value_max | parameter.max | number | False | False | Expressed in parameter.normalized_unit. |
| normalized_unit | parameter.normalized_unit | string | False | False | Registry unit of min, typ and max after conversion. |
| conversion_rule | parameter.conversion_rule | string | False | False | parameter.conversion_rule |
| value_text | parameter.value_text | string | False | False | Normalized token, canonical JSON list, or canonical JSON curve points for non-numeric value types. |
| qualifier | parameter.qualifier | string | True | False | parameter.qualifier |
| conditions_json | parameter.conditions | string | True | False | Canonical JSON condition set keyed by the dictionary row's condition names; {} when none. |
| observed_at | supply.parameter_observations.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.parameter_observations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.parameter_observations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.parameter_observations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.parameter_observations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.parameter_observations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## part_aliases

Other published names of a manufacturer part; never an identity key.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.part_aliases.kn_id | string | True | True | Manufacturer part KN ID |
| alias | part.alias | string | True | True | Other published names of the same part; never an identity key. |
| projected_at | supply.part_aliases.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.part_aliases.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## price_observations

Price breaks of an offer: a time series that never overwrites itself.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| price_id | supply.price_observations.price_id | string | True | True | Key derived from the price break and its source version |
| offer_kn_id | supply.price_observations.offer_kn_id | string | True | False | Supplier offer KN ID |
| quantity | price.quantity | integer | True | False | Break quantity, at least one |
| unit_price | price.unit_price | number | True | False | Exact unit price at the break quantity |
| currency | price.currency | string | True | False | ISO 4217 currency code |
| customer_class | price.customer_class | string | True | False | price.customer_class |
| tax_basis | price.tax_basis | string | False | False | Duties, tariffs and taxes included or excluded. |
| observed_at | price.observed_at | timestamp | True | False | UTC time the price was observed |
| source_id | supply.price_observations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.price_observations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.price_observations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.price_observations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.price_observations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## product_families

Product families a manufacturer names.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.product_families.kn_id | string | True | True | KN ID of the object |
| manufacturer_kn_id | family.manufacturer | string | True | False | Manufacturer organization that names the family. |
| name | family.name | string | True | False | family.name |
| projected_at | supply.product_families.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.product_families.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## product_models

Product models: the design that one or more manufacturer parts order.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.product_models.kn_id | string | True | True | KN ID of the object |
| manufacturer_kn_id | model.manufacturer | string | True | False | model.manufacturer |
| family_kn_id | model.family | string | False | False | model.family |
| name | model.name | string | True | False | model.name |
| projected_at | supply.product_models.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.product_models.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## stock_observations

Stock of an offer: a time series labelled stale past its freshness threshold.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| stock_id | supply.stock_observations.stock_id | string | True | True | Key derived from the stock reading and its source version |
| offer_kn_id | supply.stock_observations.offer_kn_id | string | True | False | Supplier offer KN ID |
| kind | stock.kind | string | True | False | stock.kind |
| quantity | stock.quantity | integer | True | False | Units in stock; zero is a stated value |
| expected_on | stock.expected_on | string | False | False | Partial ISO date expected stock arrives |
| observed_at | stock.observed_at | timestamp | True | False | UTC time the stock was observed |
| source_id | supply.stock_observations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.stock_observations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.stock_observations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.stock_observations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.stock_observations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## substitute_relations

Typed substitutes with their declaring source; a substitute never merges identities.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| relation_id | supply.substitute_relations.relation_id | string | True | True | Key derived from the relation and its source version |
| source_part_kn_id | substitute.source_part | string | True | False | substitute.source_part |
| target_part_kn_id | substitute.target_part | string | True | False | substitute.target_part |
| declared_by | substitute.declared_by | string | True | False | substitute.declared_by |
| kind | substitute.kind | string | True | False | substitute.kind |
| observed_at | supply.substitute_relations.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.substitute_relations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.substitute_relations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.substitute_relations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.substitute_relations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.substitute_relations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## supplier_offers

Supplier offers: one supplier SKU for one orderable variant.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| kn_id | supply.supplier_offers.kn_id | string | True | True | KN ID of the object |
| supplier_kn_id | offer.supplier | string | True | False | offer.supplier |
| sku | offer.sku | string | True | False | offer.sku |
| variant_kn_id | offer.variant | string | True | False | offer.variant |
| packaging | offer.packaging | string | False | False | offer.packaging |
| pack_quantity | offer.pack_quantity | integer | False | False | offer.pack_quantity |
| minimum_order_quantity | offer.minimum_order_quantity | integer | False | False | offer.minimum_order_quantity |
| order_multiple | offer.order_multiple | integer | False | False | offer.order_multiple |
| maximum_order_quantity | offer.maximum_order_quantity | integer | False | False | offer.maximum_order_quantity |
| ship_from_region | offer.ship_from_region | string | False | False | offer.ship_from_region |
| authorized | offer.authorized | boolean | False | False | offer.authorized |
| product_uri | offer.product_uri | string | False | False | offer.product_uri |
| projected_at | supply.supplier_offers.projected_at | timestamp | True | False | UTC knowledge time of the selected facts |
| fact_digest | supply.supplier_offers.fact_digest | string | True | False | SHA-256 over the canonical fact versions the row reflects |

## trade_declarations

Declared origin and trade classifications, each per jurisdiction and never inferred.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| declaration_id | supply.trade_declarations.declaration_id | string | True | True | Key derived from the declaration and its source version |
| subject_kn_id | supply.trade_declarations.subject_kn_id | string | True | False | Manufacturer part or orderable variant KN ID |
| jurisdiction | trade.jurisdiction | string | True | False | ISO 3166-1 alpha-2 code or EU of the jurisdiction |
| country_of_origin | trade.country_of_origin | string | False | False | Declared only; never inferred from headquarters or brand. |
| export_classification | trade.export_classification | string | False | False | ECCN or a national control-list entry. |
| tariff_code | trade.tariff_code | string | False | False | HTS, TARIC, CN HS or another customs code. |
| observed_at | supply.trade_declarations.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.trade_declarations.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.trade_declarations.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.trade_declarations.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.trade_declarations.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.trade_declarations.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## vendor_categories

Vendor category labels with native codes; crosswalked to KN schemes, never a KN class.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| category_id | supply.vendor_categories.category_id | string | True | True | Key derived from the category and its source version |
| subject_kn_id | supply.vendor_categories.subject_kn_id | string | True | False | Manufacturer part KN ID |
| label | part.vendor_category | string | True | False | Vendor category label; crosswalked to KN schemes, never a KN class. |
| code | part.vendor_category_code | string | False | False | part.vendor_category_code |
| observed_at | supply.vendor_categories.observed_at | timestamp | True | False | UTC time the value was observed |
| source_id | supply.vendor_categories.source_id | string | True | False | Qualified source catalogue ID |
| source_version_id | supply.vendor_categories.source_version_id | string | True | False | Identity source record version that stated the row |
| evidence_id | supply.vendor_categories.evidence_id | string | True | False | Evidence record carrying the full provenance |
| assertion_type | supply.vendor_categories.assertion_type | string | True | False | How the source asserts the row |
| recorded_at | supply.vendor_categories.recorded_at | timestamp | True | False | UTC knowledge time KN recorded the row |

## Contract metadata

All ODCS and KN metadata is retained in `contract.json`.
Reference definitions used for compilation are in `references.json`.
