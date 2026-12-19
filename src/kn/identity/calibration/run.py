"""Run held-out calibration and write the report under DATA_DIR."""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.contracts.model import canonical
from kn.identity.calibration.evaluate import evaluate_class
from kn.identity.calibration.inventree import samples_from_archive
from kn.identity.calibration.model import Sample
from kn.identity.calibration.pairs import latest
from kn.identity.calibration.samples import load_samples, samples_from_journal
from kn.identity.journal import Journal
from kn.identity.profiles import Profile
from kn.quality.project_root import discover_project_root
from kn.sources.seeds import reviewed_catalogue

_LOG = logging.getLogger(__name__)
PROFILE_DIR = Path("contracts/core/identity/match-profiles")
REPORT_DIR = "identity-eval"
RUN_ID = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def load_profiles(project_root: Path) -> dict[str, Profile]:
    profiles: dict[str, Profile] = {}
    for path in sorted((project_root / PROFILE_DIR).glob("*.json")):
        profile = Profile.model_validate_json(path.read_bytes())
        profiles[profile.entity_class] = profile
    return profiles


def enabled_source_ids() -> frozenset[str]:
    return frozenset(
        row["source_id"]
        for row in reviewed_catalogue(validate_profiles=False)
        if row["lifecycle_state"] == "enabled"
    )


def collect_samples(
    *,
    samples: Sequence[Sample] | None,
    sample_path: Path | None,
    data_dir: Path,
    project_root: Path,
) -> tuple[Sample, ...]:
    if samples is not None:
        return latest(samples)
    if sample_path is not None:
        return latest(load_samples(sample_path))
    journal_rows = samples_from_journal(Journal(data_dir))
    known = {item.record_id for item in journal_rows}
    archive_rows = tuple(
        item for item in _archive_samples(project_root) if item.record_id not in known
    )
    return latest((*journal_rows, *archive_rows))


def calibrate(
    samples: Sequence[Sample] | None = None,
    *,
    data_dir: Path,
    run_id: str | None = None,
    project_root: Path | None = None,
    sample_path: Path | None = None,
) -> dict[str, object]:
    root = project_root or discover_project_root()
    identifier = run_id or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    if not identifier or any(char not in RUN_ID for char in identifier):
        raise ValueError("calibration run id")
    rows = collect_samples(
        samples=samples, sample_path=sample_path, data_dir=data_dir, project_root=root
    )
    profiles = load_profiles(root)
    classes = {
        entity_class: evaluate_class(rows, profile).as_json()
        for entity_class, profile in profiles.items()
    }
    report = {
        "run_id": identifier,
        "records": len(rows),
        "classes": classes,
    }
    directory = data_dir / REPORT_DIR / identifier
    directory.mkdir(parents=True, exist_ok=True)
    sample_file = directory / "samples.jsonl"
    sample_file.write_text(
        "".join(canonical(item.as_json()) + "\n" for item in rows), encoding="ascii"
    )
    path = directory / "report.json"
    path.write_text(canonical(report) + "\n", encoding="ascii")
    _LOG.info("wrote identity calibration report %s", path)
    return {**report, "path": str(path), "action": "calibrate"}


def _archive_samples(project_root: Path) -> tuple[Sample, ...]:
    try:
        archive = Archive.configured(project_root, use_index=False)
    except ArchiveError:
        return ()
    if not archive.root.is_dir():
        return ()
    return samples_from_archive(archive, source_ids=enabled_source_ids())
