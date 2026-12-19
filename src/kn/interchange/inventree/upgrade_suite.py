"""The import and export suite of one seeded candidate stack."""

import logging
from pathlib import Path
from uuid import uuid4

from kn.interchange.inventree.client import Client, ClientError, Endpoint
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.seed import SeedError, load_catalogue, verify

CATALOGUE = Path("tests") / "fixtures" / "inventree" / "seed" / "catalogue.json"
SEED_TOKEN = "seed-token"
COMPANY_PATH = "/api/company/"
COMPANY_CURRENCY = "USD"


def run_suite(
    root: Path, instance: Instance, profile: InventreeProfile, seed_token: Path
) -> tuple[bool, tuple[str, ...]]:
    """Read the seed, list mapped resources, refuse a view-only write, and write one company."""
    # httpx logs every request at INFO; the suite reports its own failures.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    failures: list[str] = []
    if instance.ca_file is None:
        return False, ("the candidate stack has no CA file",)
    view = Endpoint(instance.url, instance.ca_file, instance.token_file)
    writer = Endpoint(instance.url, instance.ca_file, seed_token)
    try:
        _read_suite(root, view, profile, failures)
        _export_suite(view, writer, failures)
    except (ClientError, SeedError, OSError) as error:
        failures.append(str(error))
    return (not failures, tuple(failures))


def _read_suite(root: Path, view: Endpoint, profile: InventreeProfile, failures: list[str]) -> None:
    catalogue = load_catalogue(root / CATALOGUE)
    with Client(view) as client:
        verify(client, catalogue)
        for resource in profile.resources:
            try:
                client.count(resource.endpoint)
            except ClientError as error:
                failures.append(f"{resource.resource}: {error}")


def _export_suite(view: Endpoint, writer: Endpoint, failures: list[str]) -> None:
    name = f"KN upgrade {uuid4().hex[:12]}"
    body = {"name": name, "currency": COMPANY_CURRENCY}
    with Client(view) as client:
        try:
            client.create(COMPANY_PATH, body)
        except ClientError as error:
            if "HTTP 403" not in str(error):
                failures.append(f"the view-only write was not refused: {error}")
        else:
            failures.append("the view-only token created a company")
    with Client(writer) as client:
        created = client.create(COMPANY_PATH, body)
        pk = created.get("pk")
        if not isinstance(pk, int):
            failures.append("the seed token did not return the new company's key")
            return
        found = client.get(f"{COMPANY_PATH}{pk}/")
        if found.get("name") != name:
            failures.append("the written company did not read back equal")
