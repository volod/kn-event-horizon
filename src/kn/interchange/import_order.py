"""The order in which an import loads the statements of one package (`package_ties`)."""

from datetime import datetime

from kn.contracts.model import canonical
from kn.identity.tracking.delivery import Delivery
from kn.interchange.package_ties import interval, strength


def load_order(delivery: Delivery) -> tuple[datetime, int, str]:
    """Deliveries by fetch time, and of one time the strongest statement last, so it is current.

    Producer keys, digests and fetch IDs take no part. Deliveries that are equal here state the same.
    """
    (statement,) = delivery.statements
    content = [
        statement.field_id,
        statement.conditions,
        None if statement.value is None else statement.value.model_dump(mode="json"),
        [None if end is None else end.model_dump(mode="json") for end in interval(statement)],
        delivery.origin_uri,
        delivery.rights,
    ]
    return delivery.fetched_at, strength(statement.value), canonical(content)
