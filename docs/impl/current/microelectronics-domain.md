# Microelectronics Domain

The [microelectronics domain](../../design/domains/microelectronics.md) has reviewed source terms and
proposed routes. It has no crawler, no domain table and no collected data yet.

## Source dossiers

The dossiers are in `domains/microelectronics/sources/dossiers/`. Each one states the account need,
the route, the raw retention for pages, documents and datasets, the export rights, the limits and a
sample budget. A permission cites its text. Anything else is marked as an inference.

| File | Content |
| --- | --- |
| [Decision sheet](../../../domains/microelectronics/sources/dossiers/decision-sheet.md) | All sources for the owner, three answered questions, the inferences, class coverage and topics |
| [Watch topics](../../../domains/microelectronics/sources/dossiers/watch-topics.json) | Phrases in English and Ukrainian with full concept IDs, confirmed by the owner |
| `mlperf-tiny.md`, `cordis.md`, `crossref.md`, `arxiv.md` | Open data sources |
| `raspberry-pi.md`, `bosch-sensortec.md`, `sensirion.md`, `cologne-chip.md`, `boreas.md` | Manufacturers with a proposed route to files or pages |
| `nxp.md`, `curated-only-manufacturers.md` | Manufacturers for curated observations only |
| `trade-policy.md` | Official publications of the EU, US, UK, Canada and Ukraine |
| `vendor-search.md` | Terms of the ten vendors on the [search page](vendor-search.md) |
| `blocked-sources.md` | Blocked and excluded entries of the watchlist |

The owner uses KN privately and non-commercially, leaves author names out of Crossref requests and
confirmed the phrases
([record 0234](../records/0234-microelectronics-elt-authorize-microelectronics-sources.md)). The
owner then decided on all 24 sources. In the
[lifecycle registry](source-management.md#reviewed-lifecycle-registry) 11 are `sampling_authorized`,
seven are `approved` for curated observations, and six are on hold as `investigating`. Blocked and
excluded sources stay `candidate`. No sample has run.

## Findings that shape collection

- **The terms were read twice.** The
  [group audit](../records/0233-microelectronics-elt-open-source-approval-implementation-audit.md)
  compared each statement with its page. The decision sheet lists what rests on an inference.
- **Two publishers stay unknown.** The licence page of legislation.gov.uk and the API documentation of
  federalregister.gov did not open. UK data stays `owner_private` and waits. US notices come from the
  bulk files of GPO.
- **`robots.txt` decides the route.** The [engine](ingestion-engine.md#http-acquisition) honours it.
  It bars the arXiv query API, the CORDIS folder `/data/`, the full text API of `ecfr.gov` and the
  Ukrainian parliament. Crossref, CORDIS SPARQL and the GPO bulk files stay open.
- **Few manufacturers permit copies.** Only the datasheets of Raspberry Pi carry an open licence.
  Bosch Sensortec, Sensirion and Cologne Chip rest on an inference for private use. The others allow
  citations at most.
- **Classes without an open source:** microphones, LPWAN radios, application processors, image
  sensors, power management and microcontrollers with an accelerator. The
  [class table](../../../domains/microelectronics/sources/dossiers/decision-sheet.md#product-classes-of-the-comparison-profiles)
  has the detail.

## Verification

- `uv run pytest tests/sources tests/supply` checks the catalogue states and the licence matrix. An agent
  decision beyond `investigating` fails.
- [Record 0231](../records/0231-microelectronics-elt-microelectronics-source-terms-review.md) lists
  the pages read, their status and the findings.
- [Record 0233](../records/0233-microelectronics-elt-open-source-approval-implementation-audit.md) lists
  the corrections of the audit.
