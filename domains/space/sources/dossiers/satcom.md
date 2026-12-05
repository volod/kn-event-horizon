# SATCOM enriched package terms dossier

- Source ID: `space:satcom`
- Local input: `KN_SATCOM_SOURCE` selects the owner-supplied enriched directory or ZIP.
- Edition and schema: the 28 CSVs in `reference_tables_enriched/` use
  `kn.space.satcom` version `1.0.0`. The
  [package record](../../../../docs/impl/records/0070-ingestion-engine-dataset-package-locations.md#owner-supplied-enriched-zip)
  identifies the supplied ZIP and its snapshot hash.
- Cadence and limits: operator-initiated import with limits of 64 MiB for the ZIP,
  256 MiB unpacked and 512 members. Import makes zero network requests.
- Permission and handling: the owner supplied the package for local import. The
  [candidate profile](../satcom.yaml) proposes private handling, forbids redistribution,
  and awaits the owner's separate approval of enablement, licence and retention terms.
- Review evidence: the [shared runner acceptance record](../../../../docs/impl/records/0071-ingestion-engine-prefetched-dataset-method.md)
  covers the source profile, preserved bytes and rebuild.
