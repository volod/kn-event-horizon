"""Command line of the seed: load the catalogue into a test stack and print the API counts.

The shell helper (scripts/shared/inventree-testing.sh) passes the test stack's URL, CA and the
seed account's token file. Run: python -m kn.interchange.inventree.seed_command --help.
"""

import argparse
import logging
from pathlib import Path

from kn.interchange.inventree.client import Client, ClientError, Endpoint
from kn.interchange.inventree.seed import SeedError, load_catalogue, seed, verify

LOG = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="loopback https:// URL of the test stack")
    parser.add_argument("--ca-file", required=True, type=Path, help="the stack's CA root")
    parser.add_argument("--token-file", required=True, type=Path, help="the seed account's token")
    parser.add_argument("--catalogue", required=True, type=Path, help="the seed catalogue JSON")
    parser.add_argument("--verify-only", action="store_true", help="only check the counts")
    arguments = parser.parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    # httpx logs every request at INFO; the seed prints its own summary.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        catalogue = load_catalogue(arguments.catalogue)
        endpoint = Endpoint(arguments.url, arguments.ca_file, arguments.token_file)
        with Client(endpoint) as client:
            info = client.info()
            LOG.info(
                "InvenTree %s (API %s) at %s",
                info.get("version"),
                info.get("apiVersion"),
                arguments.url,
            )
            if not arguments.verify_only:
                for section, (created, total) in seed(client, catalogue).items():
                    LOG.info("%-20s created %d of %d", section, created, total)
            counts = verify(client, catalogue)
    except (ClientError, SeedError, OSError, ValueError) as error:
        LOG.error("ERROR: %s", error)
        return 1
    for section, count in counts.items():
        LOG.info("%-20s %d in the API, as expected", section, count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
