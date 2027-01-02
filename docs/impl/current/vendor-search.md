# Vendor Search

One local page forms a part request for ten vendor searches and compares the values that you note.
KN sends no request to a vendor and reads no result.

```bash
kn source search-page
```

The command writes `$DATA_DIR/vendor-search/index.html` and prints its address. Open that in a
browser. Run the command again after an update of KN. No database is needed.

## Form a request

Enter a part number or keywords, and if you like a manufacturer and a device class. The page then
says for each vendor if it fits and why not. It recognizes an exact part number and families such as
`STM32` or `AURIX`.

- **Open search** opens the results of the vendor in a new tab.
- **Copy and open** copies the request and opens the vendor. ST permits links only to its home page.
  Infineon and Datasheet Locator have no confirmed search address.

## Compare what you found

Note a value with part, parameter, unit, condition, basis and page address. Parts share a table only
when parameter, unit, condition and basis agree. Every other value is listed with what it lacks.
Nothing is ranked.

Notes from manufacturers and services stay in this browser and can be exported as CSV. Notes from
distributors and directories disappear when the page closes and are never exported.

## Vendor rules

`src/kn/supply/vendor_search/resources/vendors.yaml` holds the addresses, classes and terms. The
[dossier](../../../domains/microelectronics/sources/dossiers/vendor-search.md) has the evidence. A
vendor with `links: home_only` and a search address is refused.

## Limits

- Four search addresses (NXP, both Mouser sites, DigiKey) are marked as not confirmed on the page.
  The request is also copied, so you can paste it.
- The terms of ST and Mouser are known only from quotations. Their sites refuse a program.
- Results of several vendors in one list need a vendor API and your account.

## Verification

`uv run pytest tests/supply/test_vendor_search.py` checks the link rule, the source IDs, both
languages and that the page loads nothing. [Record 0232](../records/0232-adhoc-vendor-search.md) has
the browser check.
