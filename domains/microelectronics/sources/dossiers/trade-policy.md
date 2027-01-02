# Trade-policy publications terms dossier

Read by an agent on 2027-01-02. These sources serve the
[target-market policy](../../../../docs/design/domains/microelectronics.md#target-market-policy).
The plan task `target-market-policy-observations` uses them after the product data. None was in the
catalogue, so this review registered them. A publication describes a measure. It decides no
transaction.

Common rules of all sections:

- No account is needed for the proposed route.
- Raw texts: 3,650 days, except for the United Kingdom. Pages are not kept.
- Budget for a sample of each source: 10 requests including `robots.txt` and retries, 50 MiB in
  total, one request in 10 seconds, expiry 365 days after approval. A single file above 30 MiB stops
  the run.
- Owner decision of 2027-01-02
  ([record 0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)):
  samples of the EU, both US sources and Canada are authorized until 2028-01-02. The United Kingdom
  and Ukraine are on hold and stay `investigating`.

## European Union

- Source ID `microelectronics:eu-cellar`. First act: the dual-use regulation, Regulation (EU) 2021/821.
- Route: the public repository CELLAR on `publications.europa.eu`, by document number. Its
  `robots.txt` redirects to the one of `op.europa.eu`, which allows general paths.
- Hosts: `publications.europa.eu` and `op.europa.eu`. Content types: `application/xml`,
  `application/xhtml+xml` and `text/html`. Whether a document redirects further is unknown. A redirect
  to another host stops the run.
- EUR-Lex itself answers a program with an empty HTTP 202, so it is not the route.
- Reuse: confirmed. The [EUR-Lex legal notice][eurlex] says: "Unless otherwise specified, you can
  re-use the legal documents published in EUR-Lex for commercial or non-commercial purposes." The
  consolidated texts are under CC BY 4.0, with credit and a note of changes. Some documents have
  special conditions, which they state.
- Only the Official Journal is authentic.
- Inference: the grant belongs to the act, so it also holds for the copy in CELLAR. The
  [Publications Office notice][op] names no conditions for CELLAR and gives an address for questions.
- Export `permitted` with credit, for an act that EUR-Lex publishes and that states no special condition.

## United States, Federal Register

- Source ID `microelectronics:us-federal-register`.
- Route: the Federal Register files in the [bulk data repository](https://www.govinfo.gov/bulkdata) of
  GPO, in XML since 2000. The [developer page][gpodev] offers them for download and asks for a key only
  for its API. `robots.txt` does not bar `/bulkdata`.
- Hosts: `www.govinfo.gov`. Redirects: none. Content types: `application/xml`, `text/xml`.
- **The API of federalregister.gov is unknown.** Its [documentation][frapi] redirected to an access
  notice with a captcha in the review and again in the audit. So key, limits and terms are unknown, and
  data from it would stay `owner_private`. No sample uses it. The notice itself names the API as the
  permitted access, and `robots.txt` does not bar `/api/`.
- Reuse of the bulk files: works of the United States Government are in the public domain. [GPO
  policy][gpo] cites Title 17, Section 105. The [user guide][frug] says there are "no restrictions on
  re-use". A publication can contain material of others, which keeps its copyright. Export `permitted`.

## United States, Code of Federal Regulations

- Source ID `microelectronics:us-ecfr-bulk`. Subject: Title 15, the Export Administration Regulations.
- Route: the [bulk data repository](https://www.govinfo.gov/bulkdata) of GPO, one XML file per
  title. The full text API of `ecfr.gov` is barred by its `robots.txt`, so it is not the route.
- Hosts: `www.govinfo.gov`. Redirects: none. Content types: `application/xml`, `text/xml`.
- Reuse: the [user guide][ecug] says there are "no restrictions on re-use", and only the publishers
  may call an edition official. The XML is "not an official legal edition". Material of others keeps
  its copyright. Export `permitted`.

## United Kingdom

- Source ID `microelectronics:uk-legislation`.
- Route: the legislation.gov.uk API, which serves each item also as XML. The site was down
  (HTTP 503) in the review and again in the audit on 2027-01-02, so its `robots.txt` and licence
  page are unread. Whether `robots.txt` admits KN is **unknown**.
- Reuse: the publisher's [data documentation][ukdata] says the information is free to reuse "under a
  permissive licence, for commercial and non-commercial uses". It does not name the licence, so the
  licence is **unknown**. Inference: the [Open Government Licence 3.0][ogl].
- Limits: 3,000 requests in 5 minutes by the [fair use page][ukfair], and the crawl delay of `robots.txt`.
  A search result names 1,500 for the current policy. It refuses anonymous agents and recommends contact
  details. KN names itself as `KNEventHorizon`.
- Hosts: `www.legislation.gov.uk`. Redirects: none. Content type: `application/xml`.
- Retention: **unknown** until the licence page is read. Until then KN keeps nothing. Export:
  `owner_private`.

## Canada

- Source ID `microelectronics:ca-justice-laws`. Subject: the Export Control List.
- Route: the repository [justicecanada/laws-lois-xml][ca] on GitHub. The website of the department
  answers a program with a security check (HTTP 403), so it is not the route. The files come through
  the GitHub API, with the same inference as for [MLPerf Tiny](mlperf-tiny.md#rights-and-controls).
- Hosts: `api.github.com`, with the file endpoint `GET /repos/{owner}/{repo}/contents/{path}`. Redirects:
  none. Content type: the raw form `application/vnd.github.raw+json`.
- Reuse: the [licence file][calic] of the repository names the Open Government Licence - Canada.
  Version 2.0 permits to "copy, modify, publish, translate, adapt, distribute" with attribution.
  Export `permitted`.

## Ukraine

- Source ID `microelectronics:ua-rada-open-data`.
- The open data portal of the Verkhovna Rada offers an API. Its [page for developers][uaapi] says,
  in translation, that access is anonymous and without restrictions. The footer grants CC BY 4.0
  unless stated otherwise.
- **No route for KN today.** `robots.txt` of `data.rada.gov.ua` bars every agent that it does not name.
  That of `zakon.rada.gov.ua` did the same in the review and was refused (HTTP 403) in the audit. KN
  honours both. Ukraine as a target market stays a coverage gap
  until the portal admits the agent. The portal offers a contact form for that.

[eurlex]: https://eur-lex.europa.eu/content/legal-notice/legal-notice.html
[gpodev]: https://www.govinfo.gov/developers
[frapi]: https://www.federalregister.gov/developers/documentation/api/v1
[op]: https://op.europa.eu/en/web/about-us/legal-notices/publications-office-of-the-european-union-copyright
[gpo]: https://www.govinfo.gov/about/policies
[frug]: https://github.com/usgpo/bulk-data/blob/main/FR-XML_User-Guide.md
[ecug]: https://github.com/usgpo/bulk-data/blob/main/ECFR-XML-User-Guide.md
[ukdata]: https://legislation.github.io/data-documentation/
[ukfair]: https://legislation.github.io/data-documentation/fair-use.html
[ogl]: https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/
[ca]: https://github.com/justicecanada/laws-lois-xml
[calic]: https://github.com/justicecanada/laws-lois-xml/blob/main/LICENSE.md
[uaapi]: https://data.rada.gov.ua/open/main/api
