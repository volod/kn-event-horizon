# Cologne Chip terms dossier

## Source and documentation

- Source ID `microelectronics:V07`. Owner: Cologne Chip AG. Read by an agent on 2027-01-02.
- Terms: [imprint][imprint], under "Terms of Use / Disclaimer", section 3 "Copyright and
  Trademark".

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for the public pages. Unknown for each document | The site opened without one. No document was opened |
| Automated access | Allowed by inference | [`robots.txt`][robots] has an empty `Disallow` for every agent. No text grants it |
| Raw pages | May be kept privately, by inference | "Any duplication or use" of texts "in other electronic or printed publications" needs permission. A private archive is no publication |
| Raw documents | The same inference | The same clause |
| Raw datasets | None offered | - |
| Redistribution and export | Forbidden without permission | The same clause |

- Rate limits: none published.
- The inference needs private use, as for Bosch Sensortec. The owner confirmed private,
  non-commercial use on 2027-01-02.
- Disposition: `investigating`, recommended for approval. It is the only manufacturer
  found with a route to FPGA pages.

## Sampling decision

- Route: `html_permitted` for the GateMate pages, and files for the public datasheets that they
  link. Needs `html-page-acquisition` and `permitted-file-capture`.
- Hosts: `colognechip.com` and `www.colognechip.com`. Content types: `text/html`, `application/pdf`.
- Budget: 15 requests including `robots.txt`, redirects and retries, 60 MiB in total, 20 MiB per
  file, one request in 10 seconds, expiry 180 days after approval.
- Retention: pages 1,095 days, documents 1,095 days. Export policy `owner_private`.
- Owner decision: sample authorized on 2027-01-02, until 2027-07-01 ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[imprint]: https://colognechip.com/imprint/
[robots]: https://colognechip.com/robots.txt
