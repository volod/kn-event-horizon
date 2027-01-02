# Manufacturers for curated observations only

Read by an agent on 2027-01-02. The terms of these manufacturers forbid the copies that a crawler
makes, or their server refuses a program. Each is proposed for the route `curated_file` only: a
curator reads a public datasheet and records a value with its condition, revision, page and table.

Common rules of all sections:

- KN sends no request. Pages and documents are kept 0 days. KN stores the address, title and revision.
- Export policy `owner_private`. Nothing is redistributed.
- Budget: at most 10 documents per manufacturer read by the curator.
- Inference: a single cited value is a fact and no copy of the content. No text below says so.
- Whether a given datasheet needs an account is checked when it is read. One that does is not used.
- Owner decision of 2027-01-02
  ([record 0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)):
  ams OSRAM, NanoXplore, Blumind and SPARK are `approved` for curated observations. Teledyne DALSA
  and Teledyne e2v are on hold and stay `investigating`.

## ams OSRAM

- Source ID `microelectronics:V18`. [Terms of use](https://ams-osram.com/terms-of-use), version
  June 2022.
- 3.2: "You may not systematically download, reproduce and/or disseminate the information on the website."
- 4.1 permits access and use "for personal and non-commercial purposes". Beyond that one may not "copy;
  reproduce; ... process; use" it without consent.
- Covers: image sensors, spectral and optical sensors (`O.OPTO.CIS`, `O.OPTO.PHOT`). Condition:
  personal, non-commercial use. The owner confirmed private, non-commercial use on 2027-01-02. If
  others work with KN, exclude it.

## NanoXplore

- Source ID `microelectronics:V08`. [Legal notice](https://nanoxplore.com/legal-notice-nx/),
  October 2025.
- Section 3: "Any reproduction, distribution, modification, or use of this content without prior written
  authorization from NanoXplore is strictly prohibited."
- The clause also names "use". The inference about a single value has its weakest base here.
- Covers: FPGA and SoC FPGA (`L.PLD.FPGA.HIGH`, `L.PLD.FPGA.SOC`).

## Blumind

- Source ID `microelectronics:V09`. [Website terms](https://blumind.ai/our-policies-3/), 2025-06-19.
- Permits access "for your own personal or internal business use". One agrees "not to reproduce,
  duplicate or copy content from our website without the express written consent of Blumind".
- The use of content on another website, "including by linking or framing", needs approval. KN keeps
  the address in the private database and publishes no link to this site.
- Covers: analog inference (`L.IPU.ANALOG`).

## SPARK Microsystems

- Source ID `microelectronics:V10`. [Terms of use](https://www.sparkmicro.com/terms-of-use/), no
  date, read in full by the group audit.
- The company "owns all rights, including all copyright, in the entire content of the Website", and "no
  right, title or interest is granted in the content". No clause addresses copying, storage or automated
  access. Silence is no permission.
- The server closed the connection of a plain HTTP client twice in the first review and answered in the
  audit on the same day. `robots.txt` bars nothing. A crawler cannot rely on the server.
- Covers: ultra-wideband transceivers (`A.SC.RF`).

## Teledyne DALSA

- Source ID `microelectronics:V22`. [Terms of use](https://www.teledynedalsa.com/en/company/terms-of-use/),
  no date.
- Section 12 prohibits using the site or its content to "spider, crawl, or scrape". Section 2
  forbids to "reproduce, duplicate, copy" any part of the service.
- Covers: image sensors and infrared detectors (`O.OPTO.CIS`). The vendor watchlist marks it as a
  benchmark that needs an exception review.

## Teledyne e2v

- Source ID `microelectronics:V23`. The site links the
  [terms of Teledyne Technologies](https://www.teledyne.com/terms-of-use), valid as of 2020-01-21.
- One may not "frame, link or deep link the Website to any other website" without consent, except for
  the main address. KN keeps an address in the private database and publishes no link.
- All rights are reserved, and one agrees not to "modify, adapt or translate any portion of the Website".
  No clause addresses automated access. Silence is no permission.
- Covers: high-speed image sensors (`O.OPTO.CIS`). Benchmark with an exception review, as for DALSA.
