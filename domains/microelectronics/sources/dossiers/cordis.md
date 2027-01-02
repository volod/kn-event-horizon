# CORDIS projects terms dossier

## Source and documentation

- Source ID `microelectronics:D04`. Owner: Publications Office of the European Union, unit C.4. Read
  by an agent on 2027-01-02.
- Terms: [legal notice][legal] with the copyright notice under Commission Decision 2011/833/EU.
- Routes: [services overview][services], [SPARQL documentation][sparql] and the
  [guide for automated readers][llms], last reviewed by its publisher in 2026-05.
- Native schema: the EURIO ontology, described in the SPARQL documentation.
- Cadence: not stated on the pages that could be read.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for SPARQL and bulk files | The services overview lists both under "Services accessible without login". The extraction API needs an EU Login account |
| Automated access | Permitted through SPARQL | The guide: "use the SPARQL endpoint or bulk datasets on data.europa.eu for large-scale or automated access" |
| Raw datasets | May be kept without a time limit. For SPARQL answers by inference | The guide says "CC0 metadata + CC BY 4.0 text" about the bulk datasets. See the licence point below |
| Raw pages | Not proposed | The guide discourages scraping of project pages |
| Raw documents | Not permitted | Deliverables and publications of beneficiaries "are NOT covered by CC BY 4.0" |
| Redistribution and export | Permitted with credit and a note of changes, except the objective text until the sample shows its licence | CC BY 4.0. Text: `European Union, CORDIS -- https://cordis.europa.eu -- CC BY 4.0` |

- **The licence of SPARQL answers is an inference.** The legal notice grants CC BY 4.0 for "editorial
  content" owned by the EU. The guide lists news, summaries and programme pages as such content, and
  project objectives not. It says that the SPARQL data has "per-record licensing metadata". The sample
  reads that field first. An objective without an open licence stays private.
- **The bulk route is unresolved.** [`robots.txt`][robots] bars `/data/` for every crawler, and the guide
  confirms it. No page that could be read states the address of the bulk files. The dataset page on
  `data.europa.eu` is drawn by script and refused the page reader with HTTP 403. If the files are on
  `cordis.europa.eu/data/`, the KN engine refuses them. The SPARQL path is not barred.
- Personal data: the guide says that factsheets hold names and contact details of investigators and
  officers, which need "a separate legal basis". The queries select none of them.
- Rate limits: none published. The guide mentions a crawl delay in `robots.txt`, but the file has none.
- Disposition: `investigating`, recommended for approval through SPARQL.

## Sampling decision

- Route: `GET` requests with one reviewed query per topic that returns JSON. It selects the project
  identifier, title, objective, dates, status, programme, funding, participating organizations and
  the licence of the record. Needs `keyed-request-templates`. Inference: the address is
  `https://cordis.europa.eu/datalab/sparql`. The endpoint page is drawn by script and shows a
  program no address, so the owner or the sample confirms it first.
- Hosts: `cordis.europa.eu`. Redirects: none. Content type: `application/sparql-results+json`.
- Budget: 20 requests including `robots.txt` and retries, 50 MiB in total, 10 MiB per response, one request
  in 5 seconds, expiry 180 days after approval.
- Full scope later: Horizon Europe and Horizon 2020 projects of the approved topics, at most 100
  requests a month.
- Retention: raw 3,650 days. Export policy `permitted` with attribution, and `owner_private` for
  objectives until the sample shows their licence.
- Owner decision: sample authorized on 2027-01-02, until 2027-07-01 ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[legal]: https://cordis.europa.eu/about/legal
[services]: https://cordis.europa.eu/about/services
[sparql]: https://cordis.europa.eu/about/sparql
[llms]: https://cordis.europa.eu/llms.txt
[robots]: https://cordis.europa.eu/robots.txt
