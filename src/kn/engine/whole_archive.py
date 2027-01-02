"""Load an archive without a history as a whole, also when the rebuild that does so stops.

The load of its first page gives a source a history, and the next rebuild would then take the other pages
for ones whose load failed. So a rebuild names them all before it loads the first of them, in the file of
their source (`kn.engine.first_runs`), and removes the names after the last one. A repeat loads what is
named in the same order as the rebuild that stopped. Until then the source does not run, because the
journal would put its new page before the older ones that are still to come.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import cache, partial
from pathlib import Path

from kn.archive.model import BatchKey, Metadata
from kn.engine.first_runs import first_runs, name_rebuilding, rebuilding_sources
from kn.engine.packages.bundle import PACKAGE_MIME
from kn.engine.replay_order import Journaled


def whole_batches(
    captures: Iterable[Metadata], journaled: Mapping[BatchKey, Journaled], data_dir: Path
) -> frozenset[BatchKey]:
    """The batches to load as a whole, with those that a stopped rebuild loaded already.

    A package has its own history.
    """
    named = cache(partial(first_runs, data_dir))
    return frozenset(
        item.batch
        for item in captures
        if item.mime_type != PACKAGE_MIME
        and (
            journaled.get(item.batch) == "first"
            or item.batch.run_id in named(item.batch.source_id).rebuilding
        )
    )


def without_passed(
    order: Sequence[Metadata],
    recorded: Collection[str],
    journaled: Mapping[BatchKey, Journaled],
    whole: Collection[BatchKey],
) -> dict[BatchKey, Journaled]:
    """Leave out what a stopped rebuild passed without a statement, such as an unchanged import.

    It passed every batch before one of the same source that the journal cites. A second look would compare
    such a batch with the records of the later ones, and load it.
    """
    reached: set[str] = set()
    passed: set[BatchKey] = set()
    for item in reversed(order):
        if item.batch not in whole:
            continue
        if item.record_id in recorded:
            reached.add(item.batch.source_id)
        elif item.batch.source_id in reached and journaled.get(item.batch) == "first":
            passed.add(item.batch)
    return {batch: how for batch, how in journaled.items() if batch not in passed}


@contextmanager
def named_until_loaded(data_dir: Path, batches: Collection[BatchKey]) -> Iterator[None]:
    """Keep the names of these batches unless every one of them was loaded.

    Then no name is left, also of a source whose pages were all withdrawn since a rebuild stopped.
    """
    runs: dict[str, set[str]] = defaultdict(set)
    for batch in batches:
        runs[batch.source_id].add(batch.run_id)
    for source_id, named in runs.items():
        name_rebuilding(data_dir, source_id, named)
    yield
    for source_id in rebuilding_sources(data_dir):
        name_rebuilding(data_dir, source_id, ())
