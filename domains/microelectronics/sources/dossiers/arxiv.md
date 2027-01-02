# arXiv metadata terms dossier

## Source and documentation

- Source ID `microelectronics:D14`. Owner: arXiv. Read by an agent on 2027-01-02.
- Terms: [terms of use for arXiv APIs][tou] and [licence information][lic].
- Routes: [API manual][api], [OAI-PMH][oai] and [automated access][bots].
- Native format: Atom for the API, XML for OAI-PMH. Cadence: nightly, Sunday to Thursday.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed | The pages describe open endpoints and name no registration |
| Automated access | Conflicting for the API, permitted for OAI-PMH | See the two points below |
| Raw datasets | May be kept without a time limit | Metadata is under CC0 1.0. OAI page: it "may be reused in non-commercial and commercial systems" |
| Raw documents | Not proposed | Redistribution of an e-print "requires permission from the copyright holder" |
| Redistribution and export | Permitted for metadata | CC0 1.0 |

- Rate limits: one request every three seconds and one connection. The manual says that one call a
  day per query is enough.
- **The query API is barred for the KN engine.** The manual offers `export.arxiv.org/api/query`, but
  [`robots.txt`][robots] of that host says `Disallow: /` for every agent, and `arxiv.org` bars
  `/api`. KN honours these files, so the run would end as `permission_denied`.
- The OAI-PMH host `oaipmh.arxiv.org` has no `robots.txt` (HTTP 404). It selects by subject set and change
  date, not by phrase, and its records always hold author names.
- Disposition: `investigating`. Reserve source, used only if the owner rejects Crossref.

## Sampling decision

- No sample is proposed while Crossref is the recommended source.
- As the reserve: OAI-PMH over HTTPS on `oaipmh.arxiv.org`, the hardware architecture set, one
  period of seven days, 10 requests, 20 MiB, one request in 5 seconds. The XML method must exist
  first.
- Retention: raw 3,650 days. Export policy `permitted` for metadata without author names.
- Owner decision: on hold since 2027-01-02
  ([record 0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).
  Nothing is collected.

[tou]: https://info.arxiv.org/help/api/tou.html
[lic]: https://info.arxiv.org/help/license/index.html
[api]: https://info.arxiv.org/help/api/user-manual.html
[oai]: https://info.arxiv.org/help/oa/index.html
[bots]: https://info.arxiv.org/help/robots.html
[robots]: https://export.arxiv.org/robots.txt
