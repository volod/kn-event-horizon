"""Fixture identifiers and specialized canonical space values."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

T0 = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
DIGEST = "a" * 64
ARCHIVE_RECORD = "urn:uuid:0193a6f8-0000-5000-8000-00000000a000"
ORG = "kn:0193a6f8-0000-7000-8000-00000000a001"
VEHICLE = "kn:0193a6f8-0000-7000-8000-00000000a002"
EVENT = "kn:0193a6f8-0000-7000-8000-00000000a003"
CONSTELLATION = "kn:0193a6f8-0000-7000-8000-00000000a004"
MODEL = "kn:0193a6f8-0000-7000-8000-00000000a005"
CRAFT = "kn:0193a6f8-0000-7000-8000-00000000a006"
FACILITY = "kn:0193a6f8-0000-7000-8000-00000000a007"
TERMINAL = "kn:0193a6f8-0000-7000-8000-00000000a008"
SERVICE = "kn:0193a6f8-0000-7000-8000-00000000a009"
PLAN = "kn:0193a6f8-0000-7000-8000-00000000a00a"
FILING = "kn:0193a6f8-0000-7000-8000-00000000a00b"
PROGRAM = "kn:0193a6f8-0000-7000-8000-00000000a00c"
AWARD = "kn:0193a6f8-0000-7000-8000-00000000a00d"

SPECIAL: dict[str, dict[str, Any]] = {
    "organization": {
        "legal_name": "Fixture Operator",
        "jurisdiction": "US",
        "legal_id_value": "OP-1",
    },
    "constellation_service_tag": {"service_tag": "broadband"},
    "spacecraft_model_band": {"rf_band": "Ka"},
    "terminal_model_band": {"rf_band": "Ku"},
    "organization_alias": {"kn_id": ORG, "alias": "Fixture Op"},
    "organization_role": {"kn_id": ORG, "role": "operator"},
    "launch_vehicle": {
        "family": "Fixture",
        "variant": "F1",
        "manufacturer_kn_id": ORG,
        "provider_kn_id": ORG,
    },
    "launch_event": {
        "native_event_id": "EVT-1",
        "scheduled_time": T0,
        "scheduled_precision": "day",
        "actual_time": T0,
        "actual_precision": "minute",
        "result": "success",
    },
    "launch_payload": {
        "spacecraft_kn_id": CRAFT,
        "manifest_entry": None,
        "relationship_status": "confirmed",
    },
    "constellation": {
        "native_system_id": "SYS-1",
        "system_name": "Fixture Constellation",
    },
    "spacecraft_model": {
        "name": "Fixture Bus",
        "manufacturer_kn_id": ORG,
        "dry_mass_kg": Decimal("100"),
        "launch_mass_kg": Decimal("120"),
        "dimensions": "1.2 x 0.8 x 0.6 m",
    },
    "spacecraft": {
        "model_kn_id": MODEL,
        "norad_id": "25544",
        "cospar_id": "1998-067A",
        "catalog_status": "cataloged",
        "operational_status": "unknown",
    },
    "spacecraft_identifier": {"kn_id": CRAFT, "scheme": "norad", "value": "25544"},
    "terminal_model": {
        "model_or_mpn": "TERM-1",
        "manufacturer_kn_id": ORG,
        "mass_kg": Decimal("2.5"),
        "mass_basis": "antenna",
        "dimensions": "0.5 x 0.3 x 0.05 m",
    },
    "tariff_plan": {"service_kn_id": SERVICE, "named_offer": "Fixture Plan"},
    "tariff_observation": {
        "plan_kn_id": PLAN,
        "service_kn_id": SERVICE,
        "market": "US",
        "customer_class": "residential",
        "currency": "USD",
        "recurring_amount": Decimal("50"),
        "recurring_cadence": "month",
        "activation_cost": Decimal("10"),
        "equipment_cost": Decimal("599"),
        "financial_basis": "list_price",
    },
    "coverage_observation": {
        "coverage_kind": "provider_declared_commercial",
        "availability_status": "available",
        "source_method": "provider_map",
        "country": "US",
    },
    "maturity_assessment": {
        "stage": "bench",
        "basis": "current",
        "configuration": "rev-a",
        "assessed_on": "2026-01",
    },
    "visibility_statistic": {
        "missing_reason": "stale_elements",
        "market": "US",
        "statistic_date": "2026-01-15",
    },
    "space_weather_observation": {
        "kind": "forecast",
        "product": "noaa-scales",
        "index_or_scale": "G",
        "value_or_level": "1",
    },
    "space_weather_alert": {
        "message_type": "watch",
        "product": "noaa-alerts",
        "message_id": "ALERT-1",
    },
    "system_band_assignment": {
        "medium": "radio",
        "role": "user_terminal",
        "status": "used",
        "basis": "operator",
        "frequency_low_hz": Decimal("14000000000"),
        "frequency_high_hz": Decimal("14500000000"),
        "band_concept": "Ku",
    },
    "delivery_path_segment": {
        "gap": True,
        "from_role": "device",
        "to_role": "access_link",
        "direction": "up",
    },
    "contract_award": {
        "binding_status": "mou",
        "financial_basis": "contract_value",
        "currency": "USD",
    },
    "program": {"native_program_id": "PRG-1", "name": "Fixture Program"},
    "service": {
        "provider_kn_id": ORG,
        "named_offer": "Fixture Service",
    },
    "regulatory_record": {"administration": "FCC", "filing_id": "SAT-1"},
    "facility": {"facility_class": "ground_station", "country": "US", "organization_kn_id": ORG},
}


def object_id(table: str) -> str:
    return {
        "organization": ORG,
        "launch_vehicle": VEHICLE,
        "launch_event": EVENT,
        "constellation": CONSTELLATION,
        "spacecraft_model": MODEL,
        "spacecraft": CRAFT,
        "facility": FACILITY,
        "terminal_model": TERMINAL,
        "service": SERVICE,
        "tariff_plan": PLAN,
        "regulatory_record": FILING,
        "program": PROGRAM,
        "contract_award": AWARD,
        "organization_alias": ORG,
        "organization_role": ORG,
        "spacecraft_identifier": CRAFT,
        "constellation_service_tag": CONSTELLATION,
        "spacecraft_model_band": MODEL,
        "terminal_model_band": TERMINAL,
        "terminal_model_system": TERMINAL,
        "service_constellation": SERVICE,
    }.get(table, f"fixture:{table}")


def reference(name: str) -> str:
    return {
        "manufacturer_kn_id": ORG,
        "provider_kn_id": ORG,
        "organization_kn_id": ORG,
        "vehicle_kn_id": VEHICLE,
        "event_kn_id": EVENT,
        "site_kn_id": FACILITY,
        "constellation_kn_id": CONSTELLATION,
        "model_kn_id": MODEL,
        "spacecraft_kn_id": CRAFT,
        "launch_event_kn_id": EVENT,
        "service_kn_id": SERVICE,
        "plan_kn_id": PLAN,
        "subject_kn_id": SERVICE,
        "system_kn_id": CONSTELLATION,
        "parent_program_kn_id": PROGRAM,
        "holder_kn_id": ORG,
        "party_kn_id": ORG,
        "counterparty_kn_id": ORG,
    }.get(name, ORG)
