# Crossref metadata terms dossier

## Source and documentation

- Source ID `microelectronics:D15`. Owner: Crossref. Read by an agent on 2027-01-02.
- Terms: [REST API overview][rest]. Limits: [access and authentication][access]. Use: [tips][tips].
- Native format: JSON records of works. Cadence: records change continuously. The sampling uses periods.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed | "No sign-up is required to use the REST API" |
| Automated access | Permitted | The API is offered for it, within the published limits |
| Raw datasets | May be kept without a time limit | "almost none of the metadata is subject to copyright, and you may use it for any purpose". The tips ask users to save responses locally |
| Raw pages and documents | Not proposed | The API returns metadata, and no full text is requested |
| Redistribution and export | Permitted, abstracts excepted | "Some abstracts contained in the metadata may be subject to copyright by publishers or authors" |

- Rate limits of the public pool: one request a second and one at a time for queries. The polite
  pool allows three, but needs an email address in each request. KN uses the public pool and sends
  no address.
- `api.crossref.org` has no `robots.txt` (HTTP 404), so no rule bars the API.
- The `select` parameter limits the fields. KN asks for no abstract and no author.
- **Consequence:** Crossref keeps the institutes of authors inside the author field. Without that
  field a publication shows only its publisher and funders as organizations. The
  [decision sheet](decision-sheet.md#questions-for-the-owner) asks about it.
- Inference: a search ranks by words and does not match an exact phrase. KN therefore checks the
  phrase in the returned title. Without abstracts a topic that only the abstract names is missed.
- Disposition: `investigating`, recommended as the one publication source of the MVP.

## Sampling decision

- Route: `http_json` on `/works`, one request per approved phrase, newest first, 100 rows, fields `DOI`,
  `title`, `type`, `published`, `updated`, `publisher`, `container-title`, `funder`, `relation`, `license`
  and `URL`. Needs `keyed-request-templates`.
- Hosts: `api.crossref.org`. Redirects: none. Content type: `application/json`.
- Budget: 40 requests including `robots.txt` and retries, 20 MiB in total, 2 MiB per response, one
  request in 2 seconds, expiry 180 days after approval.
- Full scope later: at most 60 requests for each started weekly review.
- Retention: raw 3,650 days. Export policy `permitted`.
- Owner decision: pending in `authorize-microelectronics-sources`.

[rest]: https://www.crossref.org/documentation/retrieve-metadata/rest-api/
[access]: https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
[tips]: https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/
