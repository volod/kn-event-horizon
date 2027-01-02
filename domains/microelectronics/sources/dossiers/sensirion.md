# Sensirion terms dossier

## Source and documentation

- Source ID `microelectronics:V20`. Owner: Sensirion AG. Read by an agent on 2027-01-02.
- Terms: [legal notice][legal], [disclaimer][disc] and the [general terms of sale][gtc], version
  1.13 of October 2025, read in full. The terms of purchase concern suppliers of Sensirion and were
  not read.
- Fields: [coverage matrix](../../../../contracts/core/supply/coverage.yaml), channel
  `sensirion-product-pages`.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for catalogue pages | The coverage study read the SHT45 page without one |
| Automated access | Allowed by inference | [`robots.txt`][robots]: `Allow: /` for every agent. No text grants it |
| Raw pages | May be kept privately, by inference | No text read here addresses copying or storage. General copyright applies |
| Raw documents | The same inference | The same silence. The datasheets were not opened |
| Raw datasets | None offered | - |
| Redistribution and export | Not granted, so treated as forbidden | No text grants it |

- Terms of sale: section 13 keeps confidential what the parties learn in "discussions, negotiations and
  other communications". Public pages are not that. No section covers website content.
- Rate limits: none published.
- As for Bosch Sensortec, the inference needs private, non-commercial use. The owner confirmed
  private, non-commercial use on 2027-01-02.
- Disposition: `investigating`, recommended for approval.

## Sampling decision

- Route: `html_permitted` for the catalogue pages of six sensors: humidity, gas, particulate matter,
  carbon dioxide, flow and differential pressure. Files for their datasheets. Needs
  `html-page-acquisition` and `permitted-file-capture`.
- Hosts: `sensirion.com`. Redirects: none. Content types: `text/html`, `application/pdf`.
- Budget: 25 requests including `robots.txt` and retries, 80 MiB in total, 15 MiB per file, one
  request in 10 seconds, expiry 180 days after approval.
- Full scope later: the catalogue pages of active sensors, at most 120 requests a month.
- Retention: pages 1,095 days, documents 1,095 days. Export policy `owner_private`.
- Owner decision: sample authorized on 2027-01-02, until 2027-07-01 ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[legal]: https://sensirion.com/legal-notice
[disc]: https://sensirion.com/legal-notice/disclaimer
[gtc]: https://sensirion.com/media/media/file/62DE336D/691D91E3/Sensirion_AG_GTC_E_V_1_13_Columns_October_2025.pdf
[robots]: https://sensirion.com/robots.txt
