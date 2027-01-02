# Sources without a dossier

Read by an agent on 2027-01-02. These entries of the vendor watchlist get no route in the
[MVP](../../../../docs/design/spec.md#microelectronics-mvp). They stay `candidate` in the catalogue.

## Blocked

| Source | Blocker | What would open it |
| --- | --- | --- |
| Melexis, `microelectronics:V19` | The whole site answers a program with a bot check (HTTP 403), also the terms page. The terms are unread | The owner saves the terms page in `provide-supply-source-access`. It waits for `supply-crawlers` |
| STMicroelectronics and Infineon, `V01`, `V02`, `V05`, `V06`, `V12`, `V14`, `V15`, `V16` | Not reachable in the coverage study | Owned by `supply-source-terms-dossiers` |

## Excluded by their terms

| Source | Text | Result |
| --- | --- | --- |
| LYNRED, `microelectronics:V21` | The [terms](https://www.lynred.com/article/terms-use) allow only "viewing and browsing the site or ordering products". Material may not be "reproduced, downloaded, linked to another URL, copied" | Exclude. Even a citation with an address conflicts with the text |
| X-FAB, `microelectronics:V26` | The [terms](https://www.xfab.com/terms-of-use) forbid documents to be "stored in a retrieval system" and limit their use to science, education or the assessment of a business relation | Exclude. It is a foundry and sells no product of a comparison profile |

## Not a manufacturer with products

These watchlist entries find organizations or projects. They fill no product class, so their terms
were not reviewed for the MVP: FABrIC and Bonsai Micro (`D05`, `V25`), CMC (`D06`, `C14`), Photons
Canada (`V11`), C2MI (`V27`) and the Canada Semiconductor Council (`V28`, whose host refused the
connection).
