"""Closed vocabularies of the canonical space model."""

CONTRACT_ID = "kn.space.model"
CONTRACT_VERSION = "1.0.0"
STORAGE_SCHEMA = "space"
STRUCTURAL_PREFIX = "space."

COVERAGE_KINDS = (
    "provider_declared_geometric",
    "provider_declared_commercial",
    "regulatory_authorization",
    "derived_model",
    "unknown",
)
AVAILABILITY = ("available", "restricted", "planned", "waitlist", "unavailable", "unknown")
MATURITY_STAGES = (
    "simulation",
    "bench",
    "field",
    "orbital_demonstration",
    "repeat_operation",
)
MATURITY_BASES = ("current", "historical_peak")
IEEE_BANDS = (
    "HF",
    "VHF",
    "UHF",
    "L",
    "S",
    "C",
    "X",
    "Ku",
    "K",
    "Ka",
    "V",
    "W",
    "optical",
    "unknown",
)
BAND_ROLES = (
    "user_terminal",
    "gateway",
    "direct_to_device",
    "telemetry_tracking_command",
    "inter_satellite_link",
    "positioning_navigation_timing",
)
BAND_STATUS = ("used", "planned", "unconfirmed")
BAND_MEDIA = ("radio", "optical")
WEATHER_KINDS = ("observed", "forecast")
ALERT_TYPES = ("watch", "warning", "alert", "summary")
PATH_ROLES = (
    "device",
    "access_link",
    "satellite_payload",
    "onboard_store",
    "inter_satellite_link",
    "gateway",
    "network",
    "destination",
)
ID_SCHEMES = ("cospar", "norad", "manufacturer")
CATALOG_STATUS = ("cataloged", "uncataloged", "unknown")
OPERATIONAL_STATUS = ("operational", "not_operational", "unknown")
LAUNCH_RESULT = ("success", "failure", "partial", "unknown")
BINDING = ("contract", "mou", "loi", "unknown")
FINANCIAL_BASES = (
    "credit_facility",
    "contract_value",
    "list_price",
    "subsidy",
    "unknown",
)
MISSING = (
    "source_empty",
    "not_found",
    "not_disclosed",
    "requires_vendor_quote",
    "cannot_verify",
    "not_applicable",
    "stale_elements",
    "login",
    "country_not_offered",
    "no_advertised_value",
    "source_blocked",
)
QUALIFIERS = (
    "exact",
    "approx",
    "upper_bound",
    "lower_bound",
    "range",
    "min",
    "typical",
    "max",
    "nominal",
    "unknown",
)
MASS_BASES = (
    "antenna",
    "with_mount",
    "device_with_battery",
    "idu",
    "psu",
    "with_mount_cable",
    "installed",
    "packaged",
    "unspecified",
    "dry",
    "launch",
)
# Weak identity attributes cannot block a match alone.
IDENTITY_WEAK = frozenset(
    {
        "legal_name",
        "system_name",
        "mission_name",
        "name",
        "title",
        "named_offer",
        "jurisdiction",
        "country",
        "facility_class",
    }
)
