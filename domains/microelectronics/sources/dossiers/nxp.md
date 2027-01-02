# NXP terms dossier

## Source and documentation

- Source IDs `microelectronics:V03`, `microelectronics:V04` and `microelectronics:V13`. Owner: NXP
  Semiconductors. Read by an agent on 2027-01-02.
- Terms: [terms of use][tou], without a date or version, read in full by the group audit. The fields
  of the product pages are in the
  [coverage matrix](../../../../contracts/core/supply/coverage.yaml), channel `nxp-product-pages`.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for the static pages. Some documents need one | Coverage study: documents marked "Account Required" |
| Automated access | Not addressed by the terms. The server is unsteady for a plain client | HTTP 404 in the first review on 2027-01-02, and HTTP 200 for the terms and `robots.txt` in the audit on the same day. `robots.txt` bars `/search` and two folders |
| Raw pages | Only an unmodified copy for personal non-commercial use. KN does not rely on it, by inference | Content may be reproduced "in unmodified form for personal non-commercial use only". KN extracts values, and its use can go beyond one person |
| Raw documents | The same. Address and SHA-256 only | The same clause |
| Raw datasets | None offered | - |
| Redistribution and export | Forbidden | "Any other use of the Content" without written consent "is strictly prohibited" |

- AI clause, in the additional terms of the NXP MCP services: documentation reached through them may
  not be used "to train AI systems or models". The next sentence also forbids "using, accessing, or
  retaining the NXP documentation" in connection with an AI model beyond its licence, and does not
  repeat the limit to those services. So a person reads NXP datasheets for KN, and no agent does.
- Inference: one exact value with its citation is a fact and no reproduction of the page. The terms
  do not say so.
- Disposition: `investigating`, **recommended for curated datasheet observations only**. No crawler.
  Condition: personal, non-commercial use. The owner confirmed private, non-commercial use on 2027-01-02
  ([decision sheet](decision-sheet.md#questions-for-the-owner)). If others work with KN, exclude it.
  The owner can ask NXP for written consent to change that.

## Sampling decision

- Route: `curated_file`. A person reads a public datasheet and records value, condition, revision,
  page and table. Parts: MCX N and i.MX 93 or 95, and one power management part.
- Budget: no request by KN. At most 20 documents read by the curator.
- Retention: pages and documents 0 days. Curated rows stay. Export policy `owner_private`.
- Owner decision: curated observations approved on 2027-01-02, with a person as reader ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[tou]: https://www.nxp.com/company/about-nxp/our-standards/terms-of-use:TERMSOFUSE
