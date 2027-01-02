# Bosch Sensortec terms dossier

## Source and documentation

- Source ID `microelectronics:V17`. Owner: Bosch Sensortec GmbH. Read by an agent on 2027-01-02.
- Terms: [corporate information][imprint], effective 2019-11-25. The site has no terms of use. The
  [terms of delivery][gtc] of 05-2025 cover sales and software and hold no clause on website content.
- Index: the [product list for automated readers][llms] names each sensor with its datasheet. It
  marks ten sensors whose datasheet needs a login. Those give only a flyer.
- Fields: [coverage matrix](../../../../contracts/core/supply/coverage.yaml), channel
  `bosch-sensortec-product-pages`.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for product pages and public datasheets | The product list links them directly and names the exceptions |
| Automated access | Allowed by inference | [`robots.txt`][robots] bars only `/static/`, and the site publishes a list for automated readers. No text grants it |
| Raw pages | May be kept privately, by inference | Content "may not be copied, disseminated, altered or made accessible to third parties for commercial purposes". Private non-commercial copies are not named |
| Raw documents | The same inference, for public datasheets only | The same clause |
| Raw datasets | None offered | - |
| Redistribution and export | Forbidden | The same clause, and "This website does not grant a licence" |

- Rate limits: none published.
- The inference holds only while the use of KN is private and non-commercial. The owner confirmed
  private, non-commercial use on 2027-01-02
  ([decision sheet](decision-sheet.md#questions-for-the-owner)). If that changes, the source moves
  to curated observations.
- Disposition: `investigating`, recommended for approval.

## Sampling decision

- Route: `html_permitted` for the product pages of six sensors: two inertial, one magnetic, one pressure,
  one gas and one smart sensor. Files for their public datasheets. Needs `html-page-acquisition` and
  `permitted-file-capture`.
- Hosts: `www.bosch-sensortec.com`. Redirects: none. Content types: `text/html`, `application/pdf`.
- Budget: 25 requests including `robots.txt` and retries, 80 MiB in total, 15 MiB per file, one
  request in 10 seconds, expiry 180 days after approval.
- Full scope later: the sensors of the product list, at most 120 requests a month.
- Retention: pages 1,095 days, documents 1,095 days. Export policy `owner_private`.
- Owner decision: sample authorized on 2027-01-02, until 2027-07-01 ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[imprint]: https://www.bosch-sensortec.com/en/imprint.html
[gtc]: https://www.bosch-sensortec.com/media/boschsensortec/downloads/footer_files/bosch_sensortec_general_terms_and_conditions_of_delivery_version_05-2025.pdf
[llms]: https://www.bosch-sensortec.com/llms.txt
[robots]: https://www.bosch-sensortec.com/robots.txt
