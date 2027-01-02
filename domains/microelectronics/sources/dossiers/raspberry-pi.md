# Raspberry Pi terms dossier

## Source and documentation

- Source ID `microelectronics:raspberry-pi`, registered by this review. Owner: Raspberry Pi Ltd,
  United Kingdom. Read by an agent on 2027-01-02. It is not on the vendor watchlist. It is proposed
  because no manufacturer there offers microcontroller documents under an open licence.
- Terms: the licence page of the [RP2350 datasheet][rp2350], release 9 of 2026-11-19, and the
  [licence of the documentation][doclic] on GitHub.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed | The datasheet opened from its public address without one |
| Automated access | Allowed by inference | `robots.txt` of `datasheets.raspberrypi.com` and `pip-assets.raspberrypi.com` bars nothing |
| Raw documents | May be kept without a time limit, unchanged | The datasheet "is licensed under a Creative Commons Attribution-NoDerivatives 4.0 International (CC BY-ND)" |
| Raw pages | Not proposed | `www.raspberrypi.com` answers programs with a bot check (HTTP 403) |
| Raw datasets | None offered | - |
| Redistribution and export | Permitted for the unchanged document with credit. Kept private | CC BY-ND 4.0 |

- **The datasheet contradicts itself.** A later paragraph permits its use "solely in conjunction
  with the Raspberry Pi products" and prohibits "All other use". The Creative Commons grant is
  specific and cannot be withdrawn for a copy received under it. KN relies on that grant, which is
  an inference about the conflict.
- Each document states its own licence. The search result for a hardware design guide showed only the
  restrictive paragraph. The licence page of each file is therefore checked before it is kept.
- The documentation on GitHub is under CC BY-SA 4.0 by its title and link.
- Rate limits: none published.
- Disposition: `investigating`, recommended for approval.

## Sampling decision

- Route: a reviewed list of two datasheets, RP2350 and RP2040, then curated observations from them. Needs
  `permitted-file-capture`.
- Hosts: `datasheets.raspberrypi.com` and its redirect target `pip-assets.raspberrypi.com`. Content type:
  `application/pdf`.
- Budget: 10 requests including `robots.txt`, redirects and retries, 60 MiB in total, 20 MiB per
  file, one request in 10 seconds, expiry 180 days after approval. The RP2350 file has 11 MiB.
- Retention: documents 3,650 days. Export policy `owner_private`.
- Owner decision: pending in `authorize-microelectronics-sources`.

[rp2350]: https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf
[doclic]: https://github.com/raspberrypi/documentation/blob/master/LICENSE.md
