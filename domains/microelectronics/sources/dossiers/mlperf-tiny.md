# MLPerf Tiny results terms dossier

## Source and documentation

- Source ID `microelectronics:D16`. Owner: MLCommons Association. Read by an agent on 2027-01-02.
- Terms: the `LICENSE.md` of each public results repository `mlcommons/tiny_results_v0.5`, `v0.7`, `v1.0`,
  `v1.1`, `v1.2`, `v1.3` and `v1.4`, for example
  [v1.4](https://raw.githubusercontent.com/mlcommons/tiny_results_v1.4/main/LICENSE.md). The seven
  files are identical and hold the Apache License 2.0.
- Use of the name: [results messaging guidelines][msg]. Benchmark page: [MLPerf Inference: Tiny][page].
- Host rules: [GitHub terms of service][tos], section D.8, and [acceptable use policies][aup].
- Native format: one repository per round, with result files and system descriptions. The benchmark page
  shows a summary sheet in Google Drive. KN does not need it.
- Cadence: one repository per benchmark release. The page names v1.4 as the newest.

## Rights and controls

| Question | Answer | Basis |
| --- | --- | --- |
| Account | Not needed | GitHub D.8: content in a public repository is made "accessible to everyone on the internet" |
| Automated access | Permitted in moderation | The acceptable use policies define scraping and forbid only "excessive automated bulk activity" |
| Raw datasets | May be kept without a time limit | Apache 2.0, section 2: a perpetual licence to reproduce and distribute |
| Raw pages and documents | Not needed | The results are in the repository |
| Redistribution and export | Permitted with the licence and notices | Apache 2.0, section 4 |
| Showing results | Name the submitter, benchmark, version and system, and each difference in version, division or category | Messaging guidelines |

- Rate limits: none is published for file downloads. The GitHub API allows
  [60 requests an hour][rate] without an account. `codeload.github.com`, `raw.githubusercontent.com`
  and `api.github.com` have no `robots.txt` (HTTP 404), so no rule bars them. `github.com` bars
  `/*/archive/`, `/*/raw/` and `/*/tree/`.
- Inference: the address `https://codeload.github.com/mlcommons/tiny_results_<version>/zip/refs/heads/main`
  delivers a whole round in one request. No page read here documents it. The sample confirms it.
- Inference: a repository can hold submitter files with notices of their own. The sample lists them.
- Disposition: `investigating`, recommended for approval.

## Sampling decision

- Route: `bulk_file`, one archive per round, v1.4 first and v1.3 second. Needs `permitted-file-capture`.
- Hosts: `codeload.github.com`. Redirects: none. Content type: `application/zip`.
- Budget: 6 requests including `robots.txt` and retries, 300 MiB in total, 200 MiB per file, one
  request in 10 seconds, expiry 180 days after approval. A larger file stops the run.
- Full scope later: the other five rounds once, then one file per new release.
- Retention: raw 3,650 days. Export policy `permitted`, with attribution.
- Owner decision: pending in `authorize-microelectronics-sources`.

[msg]: https://github.com/mlcommons/policies/blob/master/MLPerf_Results_Messaging_Guidelines.adoc
[page]: https://mlcommons.org/benchmarks/inference-tiny/
[tos]: https://docs.github.com/en/site-policy/github-terms/github-terms-of-service
[aup]: https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
[rate]: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
