# Trade-policy publications terms dossier

Read by an agent on 2027-01-02. These sources serve the
[target-market policy](../../../../docs/design/domains/microelectronics.md#target-market-policy).
The plan task `target-market-policy-observations` uses them after the product data. None was in the
catalogue, so this review registered them. A publication describes a measure. It decides no
transaction.

Common rules of all sections:

- No account is needed for the proposed route.
- Raw texts: 3,650 days. Pages are not kept.
- Budget for a sample of each source: 10 requests including `robots.txt` and retries, 50 MiB in
  total, one request in 10 seconds, expiry 365 days after approval. A single file above 30 MiB stops
  the run.
- Owner decision: pending in `authorize-microelectronics-sources`. Catalogue state `investigating`.

## European Union

- Source ID `microelectronics:eu-cellar`. First act: the dual-use regulation, Regulation (EU) 2021/821.
- Route: the public repository CELLAR on `publications.europa.eu`, by document number. Its
  `robots.txt` is the one of `op.europa.eu`, which allows general paths.
- EUR-Lex itself answers a program with an empty HTTP 202, so it is not the route.
- Reuse: **unconfirmed at the source**. The EUR-Lex legal notice did not open. A search result
  quotes it: legal documents can be reused "for commercial or non-commercial purposes". The
  [Publications Office notice][op] grants CC BY 4.0 for its own content and refers to EUR-Lex for
  the acts.
- Retention and export: inference from that quotation. Export stays `owner_private` until the notice
  is read.

## United States, Federal Register

- Source ID `microelectronics:us-federal-register`.
- Route: the [API](https://www.federalregister.gov/developers/documentation/api/v1). The access
  notice of the site says: "programmatic access to these sites is limited to access to our extensive
  developer APIs". [`robots.txt`](https://www.federalregister.gov/robots.txt) does not bar `/api/`.
- A search result quotes the documentation: the APIs "do not require API keys". The page itself
  redirected to the access notice and was not read, so limits are unknown.
- Reuse: works of the United States Government are in the public domain. [GPO policy][gpo] cites
  Title 17, Section 105. The [user guide][frug] says there are "no restrictions on re-use". Export
  `permitted`.

## United States, Code of Federal Regulations

- Source ID `microelectronics:us-ecfr-bulk`. Subject: Title 15, the Export Administration Regulations.
- Route: the [bulk data repository](https://www.govinfo.gov/bulkdata) of GPO, one XML file per
  title. The full text API of `ecfr.gov` is barred by its `robots.txt`, so it is not the route.
- Reuse: the [user guide][ecug] says there are "no restrictions on re-use", and only the publishers
  may call an edition official. The XML is "not an official legal edition". Export `permitted`.

## United Kingdom

- Source ID `microelectronics:uk-legislation`.
- Route: the legislation.gov.uk API, which serves each item also as XML. The site was down for maintenance
  (HTTP 503), so its `robots.txt` and licence page were not read.
- Reuse: the publisher's [data documentation][ukdata] says the information is free to reuse "under a
  permissive licence, for commercial and non-commercial uses". It does not name the licence.
  Inference: the [Open Government Licence 3.0][ogl].
- Limits: 3,000 requests in 5 minutes by the [fair use page][ukfair]. A search result names 1,500
  for the current policy. It refuses anonymous agents. KN names itself as `KNEventHorizon`.
- Export: `owner_private` until the licence page is read.

## Canada

- Source ID `microelectronics:ca-justice-laws`. Subject: the Export Control List.
- Route: the repository [justicecanada/laws-lois-xml][ca] on GitHub. The website of the department
  answers a program with a security check (HTTP 403), so it is not the route.
- Reuse: the [licence file][calic] of the repository names the Open Government Licence - Canada.
  Version 2.0 permits to "copy, modify, publish, translate, adapt, distribute" with attribution.
  Export `permitted`.

## Ukraine

- Source ID `microelectronics:ua-rada-open-data`.
- The open data portal of the Verkhovna Rada offers an API. Its [page for developers][uaapi] says,
  in translation, that access is anonymous and without restrictions. The footer grants CC BY 4.0
  unless stated otherwise.
- **No route for KN today.** `robots.txt` of `data.rada.gov.ua` and of `zakon.rada.gov.ua` bars
  every agent that it does not name. KN honours it. Ukraine as a target market stays a coverage gap
  until the portal admits the agent. The portal offers a contact form for that.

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
