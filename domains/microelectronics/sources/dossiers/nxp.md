# NXP terms dossier

## Source and documentation

- Source IDs `microelectronics:V03`, `microelectronics:V04` and `microelectronics:V13`. Owner: NXP
  Semiconductors. Read by an agent on 2027-01-02.
- Terms: [terms of use][tou], without a date or version, read through a page reader that returned quotations.
  The audit compares them with the page. The fields of the product pages are in the
  [coverage matrix](../../../../contracts/core/supply/coverage.yaml), channel `nxp-product-pages`.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed for the static pages. Some documents need one | Coverage study: documents marked "Account Required" |
| Automated access | Not addressed by the terms. The server refused a plain HTTP client | HTTP 404 with an error code for the home page and `robots.txt` on 2027-01-02. A page reader opened both on the same day |
| Raw pages | Not permitted for KN | Content may be reproduced "in unmodified form" and "for personal non-commercial use only" |
| Raw documents | Not permitted for KN. Address and SHA-256 only | The same clause |
| Raw datasets | None offered | - |
| Redistribution and export | Forbidden | "Any other use of the Content" without written consent "is strictly prohibited" |

- AI clause: the terms forbid use of NXP documentation reached through the NXP MCP services "to
  train AI systems or models". KN trains no model and does not use those services.
- Inference: one exact value with its citation is a fact and no reproduction of the page. The terms
  do not say so.
- Disposition: `investigating`, **recommended for curated datasheet observations only**. No crawler.
  The owner can ask NXP for written consent to change that.

## Sampling decision

- Route: `curated_file`. A curator reads a public datasheet and records value, condition, revision,
  page and table. Parts: MCX N and i.MX 93 or 95, and one power management part.
- Budget: no request by KN. At most 20 documents read by the curator.
- Retention: pages and documents 0 days. Curated rows stay. Export policy `owner_private`.
- Owner decision: pending in `authorize-microelectronics-sources`.

[tou]: https://www.nxp.com/company/about-nxp/our-standards/terms-of-use:TERMSOFUSE
