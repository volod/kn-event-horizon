"""Extension points for source mappings into canonical space tables.

SATCOM snapshot rows keep their source identity. A mapping may propose canonical facts later;
it never rewrites imported snapshot rows as canonical objects.
"""

from dataclasses import dataclass

SATCOM_CONTRACT = "kn.space.satcom"
CANONICAL_CONTRACT = "kn.space.model"
IMPORT_WRITES_CANONICAL = False


@dataclass(frozen=True)
class SourceMapping:
    source_table: str
    canonical_tables: tuple[str, ...]
    note: str


# Reviewed candidates only. Importing SATCOM does not write these canonical tables.
SATCOM_MAPPINGS: tuple[SourceMapping, ...] = (
    SourceMapping("organizations", ("organization",), "Source org IDs stay snapshot-scoped."),
    SourceMapping(
        "spacecraft_models",
        ("spacecraft_model", "spacecraft"),
        "A source model row may name one spacecraft; catalog IDs stay on the individual.",
    ),
    SourceMapping(
        "launch_vehicles",
        ("launch_vehicle",),
        "Family and configuration stay distinct.",
    ),
    SourceMapping(
        "launch_configurations",
        ("launch_performance",),
        "Capacity stays tied to orbit and recovery assumptions.",
    ),
    SourceMapping(
        "launch_events_contracts",
        ("launch_event", "contract_award"),
        "A mixed source table does not collapse events and awards.",
    ),
    SourceMapping(
        "constellations_programs",
        ("constellation", "program"),
        "Program, constellation and service stay distinct.",
    ),
    SourceMapping("services_offerings", ("service", "tariff_plan"), "An offer is not a price."),
    SourceMapping("terminal_models", ("terminal_model",), "Each mass keeps its basis."),
    SourceMapping(
        "financial_observations",
        ("tariff_observation", "contract_award"),
        "Financial basis stays on the observation.",
    ),
    SourceMapping(
        "evidence_claims",
        (),
        "Source claims keep qualifiers and missing reasons; they are not canonical facts.",
    ),
    SourceMapping("parameter_gaps", (), "Missing reasons stay missing reasons, never zero."),
)


def mapping_for(source_table: str) -> SourceMapping:
    for item in SATCOM_MAPPINGS:
        if item.source_table == source_table:
            return item
    raise KeyError(source_table)
