# Vendor search terms dossier

Read by an agent on 2027-01-02 for the vendors that the owner named. The owner asked to approve each
source "if it is within license usage". This page applies that condition.

**Approved by the owner's condition:** opening the search of each vendor in the browser of the
operator, as the page of [vendor search](../../../../docs/impl/current/vendor-search.md) does. **Not
approved:** a program that fetches, stores or republishes results. No text below permits that for KN
without an account or consent. The approval changes no state in the lifecycle registry, because
`approved` there opens collection.

## Terms by vendor

| Vendor | What the text says | Opened by the page |
| --- | --- | --- |
| STMicroelectronics | Terms (`www.st.com/content/st_com/en/about/terms-of-use.html`), quoted by a search result: one may not "create a link to any part of the ST Sites other than the home page", and may not access the site "through automated means". The site did not answer a program | Home page. The request is copied |
| Infineon | [Terms of use][ifx], read: permission to "download, reproduce, display and distribute the Materials" "solely for informational and non-commercial or personal use", unchanged and with the source named. `robots.txt` bars `*/search*` for programs | Search page. The request is copied, because the address form is not confirmed |
| NXP | See the [NXP dossier](nxp.md), read: "for personal non-commercial use only". `robots.txt` bars `/search` for programs | Search address, not confirmed |
| Teledyne DALSA | [Terms][dalsa], read: no right to "reproduce, duplicate, copy", and a ban to "spider, crawl, or scrape". No clause on links | Search form of the site |
| CMC Microsystems | [Terms page][cmc], read: conditions for accounts and subscriptions, all rights reserved. None on website content. The PDF catalogue that the owner named was not found | Search form of the site |
| Datasheet Locator | [Disclaimer][dsl], read: free tool, no licence text. It links to the manufacturer and needs the manufacturer and an exact part number | Home page. The request is copied |
| GlobX | [Imprint][globx], read: any reproduction "of the web pages, data or any part" is prohibited without consent | Search form of the site |
| Mouser, Europe and Canada | [API terms][mouser], quoted by a search result: one may not "cache, record, pre-fetch, or otherwise store any portion". The site denies programs. The API needs a key | Search address, not confirmed |
| DigiKey | [API agreement][dk], read: an internal application "to automate and enhance your purchasing", no "database of information", DigiKey named as source. A search result says the website terms forbid robots and scrapers. The API needs an account | Search address, not confirmed |

- Inference: a link that the operator clicks is normal use of a public search. Only ST restricts it,
  so the page shows its other addresses as text.
- Inference: one value that a person notes with its citation is a fact. The page keeps such notes
  only for manufacturers and services. Notes from distributors and directories are neither stored
  nor exported.
- Infineon and NXP tie use to non-commercial or personal purposes. The
  [decision sheet](decision-sheet.md#questions-for-the-owner) holds the answer of the owner:
  private and non-commercial.

## Results of several vendors inside KN

This needs the DigiKey, Mouser or Nexar API with the owner's account. DigiKey and Mouser permit
display with attribution and forbid storage, so such a list can only be shown live.
`supply-source-terms-dossiers` and the crawler tasks of `supply-crawlers` own that decision.

[ifx]: https://www.infineon.com/legal/usage-terms
[dalsa]: https://www.teledynedalsa.com/en/company/terms-of-use/
[cmc]: https://www.cmc.ca/terms-and-conditions/
[dsl]: https://www.datasheetlocator.com/
[globx]: https://globx.eu/imprint
[mouser]: https://www.mouser.com/apiterms/
[dk]: https://developer.digikey.com/api-user-agreement
