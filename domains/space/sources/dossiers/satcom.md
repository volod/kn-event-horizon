# SATCOM enriched package terms dossier

- Source ID: `space:satcom`
- Local input: `KN_SATCOM_SOURCE` selects the owner-supplied enriched directory or ZIP.
- Edition and schema: the 28 CSVs in `reference_tables_enriched/` use
  `kn.space.satcom` version `1.0.0`. The
  [package record](../../../../docs/impl/records/0070-ingestion-engine-dataset-package-locations.md#owner-supplied-enriched-zip)
  identifies the supplied ZIP and its snapshot hash.
- Cadence and limits: operator-initiated import with limits of 64 MiB for the ZIP,
  256 MiB unpacked and 512 members. Import makes zero network requests. Status marks the
  source stale after 14 days without a confirmed run.
- Permission and handling: the source owner approved the [local import profile](../satcom.yaml)
  on 2026-12-05 under decision `approve-satcom-source-0072`. This grants private local
  import and replay with 3,650 days of raw retention. Redistribution is forbidden and export
  is owner-private. Remote collection, scheduled runs and distribution require separate decisions.
- Approved input: the owner-supplied enriched package with snapshot
  `7ec6001f0d41b91f287003ba00c893c08a96ba69ad0979d7fb1707ded6b0c7dd`.
- Review evidence: the [shared runner acceptance record](../../../../docs/impl/records/0071-ingestion-engine-prefetched-dataset-method.md)
  covers the source profile, preserved bytes and rebuild. The [fixture report](satcom-fixtures.xml)
  records the checks for this enablement decision.
