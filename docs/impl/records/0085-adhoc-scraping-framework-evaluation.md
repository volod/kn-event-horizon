# 0085 Scraping framework evaluation

## Work contract

Direct request: decide whether to use Scrapy for site scraping, with auth profiles where needed.
Find the best standard scraping framework that offers integrity and error propagation, then
update the specification and the tasks. The candidates are measured against the shipped
[ingestion engine](../current/ingestion-engine.md), which the
[supply crawler tasks](0084-adhoc-supply-crawler-tasks.md) build on.

## Implementation and decisions

The shipped engine already owns most of the rules a framework would bring:

- the HTTPX transport, with DNS vetting and address pinning, exact host allowlists, and checked
  redirects;
- RFC 9309 robots handling;
- request budgets reserved in PostgreSQL, and a shared rate window;
- bounded retries that honour `Retry-After`, and conditional requests;
- WARC capture of wire bytes with credential redaction;
- replay checked by profile and code digests;
- standard error codes with retry classes, run statuses, per-record quarantine, batch stops, and
  one checkpoint transaction.

It lacks auth profiles beyond Bearer, more than one fixed `GET` per run, and HTML pages.

| Criterion | Scrapy 2.x | Crawlee for Python | Shipped engine plus `parsel` |
| --- | --- | --- | --- |
| Licence and runtime | BSD; asyncio reactor default since 2.13 | Apache-2.0; asyncio, typed | Existing code; `parsel` is BSD |
| Integrity capture | No WARC in core; third-party `scrapy-warcio` or `scrapy-webarchive` | Web-archive guide; no WARC core | WARC 1.1 with redaction and replay digests (shipped) |
| Error propagation | Errbacks, signals, stats, and close reason; a crawl with failed requests can exit 0 by design | `error_handler` and `failed_request_handler` | Standard codes, `partial`, `failed`, and `blocked` statuses, exit status 1 (shipped) |
| Network safety | No built-in address pinning or private-range refusal | Recommends egress blocking | Pinned vetted addresses (shipped) |
| Politeness | Protego robots, AutoThrottle, retry middleware | Retries, autoscaling | Robots, budget, and rate window in PostgreSQL (shipped) |
| Auth | Middleware written per project | Session pool | Bearer now; API key and OAuth 2.0 client credentials planned |
| Conflicts with the spec | A second scheduler, retry, cache, and dupefilter would duplicate engine rules | Proxy rotation, sessions, and fingerprints are anti-blocking tools the spec forbids | None |

Decision:

- Neither Scrapy nor Crawlee is embedded. Either would run a second implementation of the
  engine's rules, which the project rules forbid. Each would also need adapters to restore
  address pinning, WARC replay, and the standard error codes.
- Scrapy's selector library `parsel` is adopted for HTML parsers. It runs standalone over bytes
  that the engine archived.
- OAuth 2.0 client credentials are written on the engine's own transport, without Authlib. The
  token request then keeps the allowlist, the budget, and redaction.
- Website logins are automated at the owner's request (amended the same day). `form_login` and
  `session_import` profiles use the owner's own account. Each needs a dossier finding that the
  account terms permit automated access and an approval that names the account. A captcha, MFA
  prompt, or consent page stops the run as `auth_failed` and is never solved. The owner then
  imports a browser session. Login runs on the engine transport with a per-run cookie jar, so no
  browser or framework is needed.
- Reconsider a framework only if a reviewed source needs a crawl breadth that bounded discovery
  cannot serve within its budget.

Changes:

- [Specification](../../design/spec.md#architecture): the stack row now lists `parsel`, and a
  new paragraph records the framework decision.
- [Source safety](../../design/spec.md#source-safety-and-data-rights): credentials enter only
  through auth profiles. Automated login is gated on the account terms and a named approval.
- The crawler access block lists the auth profile, request templates, and discovery scope.
- [Ingestion engine](../../design/spec.md#ingestion-engine): new rules on acquisition profiles,
  integrity, and error propagation. `ingestion-engine` returns to `planned`.
- Plan: `source-auth-profiles`, `source-login-profiles`, `keyed-request-templates`, and
  `html-page-acquisition` join the `supply-crawlers` group. The NXP crawler requires the login
  profiles. The review kit requires the HTML task. The DigiKey crawler requires the
  auth profiles. The crawler tasks name the profile and template they use.

Sources (read 2026-12-09):

- [Scrapy asyncio documentation](https://docs.scrapy.org/en/2.13/topics/asyncio.html)
- [Scrapy exit code issue](https://lightrun.com/answers/scrapy-scrapy-scrapy-does-not-use-a-non-zero-exit-code-when-a-scrape-fails)
- [scrapy-warcio](https://pypi.org/project/scrapy-warcio)
- [scrapy-webarchive](https://pypi.org/project/scrapy-webarchive/)
- [Crawlee error handling](https://crawlee.dev/python/docs/guides/error-handling)
- [Crawlee session management](https://crawlee.dev/python/docs/guides/session-management)
- [Crawlee scraping security](https://crawlee.dev/python/docs/guides/security-of-web-scraping)
- [parsel](https://pypi.org/pypi/parsel)
- [Authlib HTTPX client](https://docs.authlib.org/en/stable/oauth2/client/http/index.html)

## Acceptance evidence

Status: accepted (specification and plan change).

- `make lint-spec-plan`: 0 findings.
- `make plan-status`: 147 tasks, agent lane 123, human lane 24.

## Handoff

- Task counts: 143 to 147 (agent lane 119 to 123; CLEAR 105 to 109).
- `ingestion-engine` moves from `shipped` to `planned` until the four engine tasks are accepted.
- Next ready engine tasks with no prerequisites: `source-auth-profiles` and
  `keyed-request-templates`.
