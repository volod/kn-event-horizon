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
| Automated access | Permitted through the REST API, by inference | See the point on GitHub below |
| Raw datasets | May be kept without a time limit | Apache 2.0, section 2: a perpetual licence to reproduce and distribute |
| Raw pages and documents | Not needed | The results are in the repository |
| Redistribution and export | Permitted with the licence and notices | Apache 2.0, section 4 |
| Showing results | Name the submitter, benchmark, version and system, and each difference in version, division, category, verification, scenario or chip count. A footnote adds the division, scenario, source and date of retrieval, result ID and trademark text. For a result that was not verified it also says: "Result not verified by MLCommons Association." | Messaging guidelines |
| Comparing results | Never with a result that is not from MLPerf. Only compatible versions of one benchmark and scenario. Only the measured system power counts as power | Messaging guidelines |
| Time of publication | Others than submitters wait two weeks after the official publication of a version | Messaging guidelines |

- **GitHub permits by inference.** The acceptable use policies name only two uses of information from
  the service: research with open access publications, and archiving. They add that scraping "does
  not refer to the collection of information through our API". Section D.8 says: "Unless
  specifically set forth herein, these Terms do not restrict lawful access to or use of the contents
  of public repositories by third parties". KN takes files under an
  open licence through the API and keeps them in an archive. No text names this case.
- Rate limits: the API allows [60 requests an hour][rate] without an account. None is published for
  the download host. `api.github.com` and `codeload.github.com` have no `robots.txt` (HTTP 404), so no
  rule bars them. `github.com` bars `/*/archive/`, `/*/raw/`, `/*/tree/` and `*/zipball/`.
- The [archive endpoint][zip] `GET /repos/{owner}/{repo}/zipball/{ref}` delivers a whole round and
  answers with a redirect. Inference: the redirect goes to `codeload.github.com`. The sample
  confirms it.
- GitHub advises a commit ID as `ref`, because a branch can move. The packed bytes can still change.
- Inference: a repository can hold submitter files with notices of their own. The sample lists them.
- Disposition: `investigating`, recommended for approval.

## Sampling decision

- Route: `bulk_file`, one archive per round, v1.4 first and v1.3 second. Needs `permitted-file-capture`.
- Hosts: `api.github.com` and its redirect target `codeload.github.com`. Content type: `application/zip`.
- Budget: 10 requests including `robots.txt`, redirects and retries, 300 MiB in total, 200 MiB per
  file, one request in 10 seconds, expiry 180 days after approval. A larger file stops the run.
- Full scope later: the other five rounds once, then one file per new release.
- Retention: raw 3,650 days. Export policy `permitted`, with attribution.
- Owner decision: sample authorized on 2027-01-02, until 2027-07-01 ([record
  0234](../../../../docs/impl/records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).

[msg]: https://github.com/mlcommons/policies/blob/master/MLPerf_Results_Messaging_Guidelines.adoc
[page]: https://mlcommons.org/benchmarks/inference-tiny/
[tos]: https://docs.github.com/en/site-policy/github-terms/github-terms-of-service
[aup]: https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
[zip]: https://docs.github.com/en/rest/repos/contents
[rate]: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
