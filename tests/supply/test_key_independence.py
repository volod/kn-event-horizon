"""Current supply readings and declared origins do not depend on row keys.

The expected outcomes are literal: they are the key-independent baseline of record 0138.
"""

from datetime import timedelta
from decimal import Decimal

from kn.review.model import digest
from kn.supply.declarations import TradeDeclaration, declared_origin
from kn.supply.observations import PriceBreak
from kn.supply.series import default_freshness, label
from tests.every_case import every_case
from tests.key_schemes import SCHEMES, archive_id, keys_from
from tests.sample_keys import sample_key
from tests.supply.fixtures import MAKER_SOURCE, REEL, T0, price, provenance

SOON = T0 + timedelta(hours=1)


def quoted(scheme: str, amount: str, version: str, **changes: object) -> PriceBreak:
    """A price whose source version and evidence IDs are replaced with the keys."""
    data = price(amount=amount).model_dump()
    ids = {
        "source_version_id": digest([scheme, version]),
        "evidence_id": sample_key("evidence", f"{scheme}/{version}"),
    }
    return PriceBreak.model_validate({**data, **ids, **changes})


def origin(scheme: str, country: str, version: str, hours: int = 0) -> TradeDeclaration:
    return TradeDeclaration(
        **provenance(
            MAKER_SOURCE, archive_id(scheme, version), T0 + timedelta(hours=hours)
        ).model_dump(),
        subject_kn_id=REEL,
        jurisdiction="US",
        country_of_origin=country,
    )


@every_case("scheme", SCHEMES)
def test_different_readings_at_the_newest_time_conflict(scheme: str) -> None:
    with keys_from(scheme):
        old = quoted(scheme, "5.00", "0", observed_at=T0 - timedelta(hours=1))
        rows = [old, quoted(scheme, "4.21", "1"), quoted(scheme, "4.35", "2")]
        for moment in (SOON, T0 + timedelta(seconds=default_freshness(PriceBreak) + 60)):
            found = {item.reading.unit_price: item.label for item in label(rows, moment)}
            assert found == {
                Decimal("5.00"): "superseded",
                Decimal("4.21"): "conflict",
                Decimal("4.35"): "conflict",
            }
        # A later reading settles the series.
        rows.append(quoted(scheme, "4.40", "3", observed_at=T0 + timedelta(minutes=30)))
        found = {item.reading.unit_price: item.label for item in label(rows, SOON)}
        assert found[Decimal("4.40")] == "current"
        assert list(found.values()).count("superseded") == len(rows) - 1


@every_case("scheme", SCHEMES)
def test_equal_readings_at_the_newest_time_share_one_label(scheme: str) -> None:
    with keys_from(scheme):
        rows = [quoted(scheme, "4.21", version) for version in ("1", "2")]
        assert [item.label for item in label(rows, SOON)] == ["current", "current"]
        late = T0 + timedelta(seconds=default_freshness(PriceBreak) + 60)
        assert [item.label for item in label(rows, late)] == ["stale", "stale"]


@every_case("scheme", SCHEMES)
def test_different_origins_declared_at_the_newest_time_conflict(scheme: str) -> None:
    with keys_from(scheme):
        tied = [origin(scheme, "MY", "1"), origin(scheme, "CN", "2")]
        found = declared_origin(tied, REEL, "US")
        assert found.country is None and found.conflicting == ("CN", "MY")
        agreed = declared_origin([tied[0], origin(scheme, "MY", "3")], REEL, "US")
        assert agreed.country == "MY" and agreed.conflicting == ()
        newer = declared_origin([*tied, origin(scheme, "PH", "4", hours=1)], REEL, "US")
        assert newer.country == "PH" and newer.conflicting == ()
