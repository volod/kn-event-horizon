# Core efficiency investigation

Decision for the [operations evaluation](spec.md#operations-hardening): retain Python as the
control plane and test a bounded native worker against an optimized Python baseline. A full
rewrite remains unproven. The objective is more independently supported findings within fixed
CPU, memory and analyst time, with identical evidence and access controls.

## Local feasibility probe

The [batch mapper](../../src/kn/engine/batch.py) retains mapped rows and source keys and checks
the whole batch for duplicates before loading. Even quarantined keys matter. The
[book audit](../impl/records/0081-book-sources-book-sources-implementation-audit.md) reports
410 MiB peak RSS for one source run. That is a different workload and does not attribute memory
to duplicate checks. PostgreSQL, Arrow, dashboards and inference have separate costs.

Synthetic standalone test on Linux, Python 3.12.16 and rustc 1.99.1 with `-O`. Generate one
million UTF-8 lines with zero-based index i, source followed by i modulo 8, a tab, terminal-
followed by i padded to nine digits and LF. Append the first line again. For each fresh process
redirect the same file to stdin and assert one million distinct keys and a duplicate flag.
Alternate forward and reverse order for ten rounds. Medians include startup and input reading,
exclude compilation, and use GNU time user plus system seconds and maximum RSS in KiB.

| Variant | CPU seconds | Peak KiB |
| --- | ---: | ---: |
| Python text iteration, strip LF, set of strings and row count | 0.400 | 121514 |
| Rust locked stdin lines, growing HashSet of owned strings | 0.490 | 121712 |
| Rust read to one String, count lines, reserve HashSet and borrow slices | 0.095 | 63232 |

An earlier two-way run gave 0.535 CPU seconds for both growing sets. At 200k distinct keys
the growing Rust set used 17848 KiB versus 35286 for Python over six rounds. Capacity steps
and timing variability matter. Raw scripts and readings are local under
`$DATA_DIR/perf-rust-VWEfuWsi/`. The combined change in allocation and representation wins
this test. It does not isolate the effect of language. Reading an unbounded stream into one
string is unsuitable for production. These valid synthetic keys omit validation, object
construction, mapping, database writes and worker transfer. Production already needs mapped
objects. Building a second index in another process could increase total memory.

## Architecture options and experiment

- Profile cold and warm archive replay, parsing, validation, identity matching, duplicate
  checks, projection and database time separately. Measure allocations retained across pages.
  Bound expected gains by the measured share of the stage. Removing a stage costing 10 percent
  of CPU can save at most 10 percent of total CPU. Because one native worker could own several
  adjacent stages, bound the gain by the combined share of any contiguous stage set it could
  own. Bound peak memory by the retained bytes attributable to that set at the measured peak,
  not by a sum of shares. When no such set can reach the adoption gate, close the comparison on
  Python profiling alone without provisioning a Rust toolchain.
- Measure steady-state RSS and idle CPU for every service as the denominator for any claimed
  saving. Scheduled KN runs execute in the Kestra process runner and manual CLI runs fall under
  the on-demand tools budget, so the spec's starting budgets only give an upper bound until
  measured.
- First test compact Python keys, bounded staging and existing Arrow or database operations.
  Preserve whole-batch stop, quarantine, ordering and checkpoint semantics. Include a huge
  batch, many small batches and a duplicate on the final page. Cap temporary disk usage.
- For a dominant CPU or memory stage, prototype safe Rust over bounded batches with a versioned
  schema, stable IDs, explicit error codes and backpressure. Compare a coarse worker boundary
  with an [in-process binding](https://pyo3.rs/main/) only if copying dominates. Include
  serialization and both processes. Handle cancellation, malformed input, crashes and retry.
  Keep credentials, network access, review policy and transaction ownership in Python.
- AI integration comes from typed inputs, bounded retrieval, evidence IDs, reproducible tool
  calls and validation of model outputs. Cache permitted work by input and model revision.
  Invalidate on rights changes. Measure tokens, inference time and accelerator memory separately.
  A faster parser cannot reduce inference work by itself.

Use identical snapshots, fixed concurrency and host limits. Alternate implementations for at
least ten paired runs per workload for throughput and resource use. Test latency limits
separately with at least 1,000 samples per workload and implementation. Report medians, spread,
p95 latency, whole-job CPU seconds,
cgroup peak memory, disk I/O and throughput. Include idle service costs separately. Compare
canonical results, citations, rights exclusions, failures and recovery exactly. For discovery
also report CPU seconds per independently confirmed lead at equal review budget and recall.
With no confirmations report the cost and zero yield, leaving the ratio undefined.

Proposed adoption gate: at least 25 percent lower median end-to-end CPU or peak memory versus
the best equivalent Python path on the target workload, savings in at least eight of ten pairs,
no more than 5 percent regression in the other resource or p95 latency on either workload,
and all existing budgets and parity checks pass. The latency condition passes only if the upper
bound of a bootstrap 95 percent interval for the p95 ratio, candidate over baseline, is at most
1.05. Otherwise retain Python or report inconclusive
measurements. Before adoption cost packaging, pinned toolchains, CI, maintenance and rollback.
Require a separate decision for production Rust and a new scope review for any broader rewrite.
