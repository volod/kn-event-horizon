# Vendor search page

## Work contract

Direct request of the owner: check the named producers, directories and distributors and approve
them "if it is within license usage". Where a vendor has a search, create a search page of the
application to form a request and analyse products of several vendors. Named were
STMicroelectronics, Infineon, NXP, Teledyne DALSA, CMC Microsystems, Datasheet Locator, GlobX,
Mouser (Europe and Canada) and DigiKey.

## Implementation and decisions

- **Approval.** The owner's condition is met for opening each search in the browser, and for nothing
  more. The [dossier](../../../domains/microelectronics/sources/dossiers/vendor-search.md) cites the
  terms. No lifecycle state changed, because `approved` there opens collection, which no text read
  here permits without an account or consent.
- **No results inside KN.** The page forms requests and opens searches. Reading results by program was
  not built: the terms of ST, Teledyne DALSA and DigiKey forbid it, and DigiKey and Mouser forbid storage.
- **Local file.** The product had no web interface. A file without a server, a dependency or a
  network request is the smallest form that works. The specification has the new capability
  `vendor-search`.
- **Comparison.** It uses the values that the operator notes, and the rule of the domain: no
  comparison under unequal conditions.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1. `contracts/core/supply/coverage.yaml` | The matrix said that the Infineon terms return HTTP 404. They moved to `/legal/usage-terms` and open | Fixed: read, `restricted`. `tests/supply` passes |
| D-2. ST and Mouser terms | Both sites refuse a program. Their rules rest on a search result | `supply-source-terms-dossiers`: confirms or corrects the quotations and the vendor rules |
| D-3. ST addresses on the page | The first version linked the ST terms and noted ST pages, although ST permits its home page only | Fixed: shown as text. Browser check passes |
| D-4. Results of several vendors in one list | It needs the DigiKey, Mouser or Nexar API and the owner's account | `supply-source-terms-dossiers`: says for each API if live display beside other vendors is permitted |
| D-5. `src/kn/supply/vendor_search/page.py` | The page took its texts by key prefix. The catalog check then reported 72 unused keys, and a missing text would have shown as `undefined` | Fixed: `messages.py` names each key, and the page test compares the texts that the script asks for. `make catalog-check` passes |

## Acceptance evidence

Status: accepted.

- `make ci-task`: exit 0, 3315 passed and static checks passed. Two earlier runs failed: one on the
  catalog check (D-5), one on the recorded `kn source --help` text, which now lists the command.
- Browser check in headless Chrome with `window.open` replaced, so no vendor was contacted: 19
  checks passed. They cover the fit of each vendor, encoding, the ST rule, comparison, storage,
  export and both languages. The narrow layout hid the buttons at first and was corrected.
- Not checked: the search addresses of NXP, Mouser and DigiKey against the live sites. The page
  marks them.
- Not run: `make ci-release`, which belongs to a group audit. No independent review, because this is
  a direct request.

Counts: 218 tasks before and after, 194 agent and 24 human. New capability: `vendor-search`.
