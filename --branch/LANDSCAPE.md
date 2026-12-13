# Works this bench compares itself to

Rule: every row names a link, the date it was read, and **what they have that we lack**.
No row claims "best". We have not surveyed exhaustively: a work missing here is not evidence
that no work does it.

Read on 2026-12-13.

| work | what it does | what we lack | link |
|---|---|---|---|
| **OpenSSF Privateer** | evaluation harness for plugins against control catalogs (OSPS baseline), a `pvtr benchmark` command, and evaluation logs that are published per run | **adopters, a plugin ecosystem, and a public log of runs by someone other than us** — our `selftest` is green on 4 matrix cells, but no external instrument has been put on this bench | <https://privateerproj.com/reference/cli/> |
| **"Who Validates the Validator?"** (Zenodo 21923296, v6, 2026-08-13) | a pre-registered measurement programme for validating a scorer: fault-injection matrix, negative-control classes, mutation protocol, and a public correction ledger | **pre-registration, a public correction ledger, and a written account of what our negative controls do not cover** (read at abstract level; full text not fetched) | <https://zenodo.org/records/21923296> |
| **"Do Agent Benchmarks Do What They Say?"** (arXiv 2609.37315, 2026-09) | executable-contract audit of tool-using agent environments with injected defects; reports that 5 negative controls were flagged 2, and 29 of 33 scored misses had a covering clause but no probe | **an audit of other people's benches, and a corpus of injected defects that other benches can run** (abstract level) | <https://scixplorer.org/abs/2026arXiv260937315B/abstract> |
| **W3C Agent Conformance CG v0.1 format** | per-check report shape with five states (pass / fail / not-exercised / inconclusive / void) and evidence objects with five slots | **declared conformance to that shape**: our per-check JSON carries `status / why / evidence / negative_control`, which is not the same field set | <https://lists.w3.org/Archives/Public/public-agent-conformance/2026Oct/att-0120/main.pdf> |
| **Judge-calibration write-ups** (industry articles, e.g. "评测系统也要被评测") | mutation testing and human calibration of LLM judges | **human calibration of our own checks** — our negative controls are code, not people | <https://cloud.tencent.com.cn/developer/article/2779126> |

## What this bench does that we can defend, and what we cannot

Defendable, because it is checked on every push (`.github/workflows/ci.yml`):

1. `aitb selftest` must print `EXPECTED-RED` and exit 0 — a run that never showed red is not green.
2. A negative control edited to be unfailable must turn the run red (`negctl_violations=1`, exit 1).
3. Negative vectors must be rejected, and a second implementation (Go) must agree with the first (Python).

Not defendable: that this idea is ours, or that no other work does it. Rows 2 and 3 above say
otherwise, and they were written before this page.

## What would make this page shorter

- an external instrument on the bench (names the bench, runs `aitb selftest`, publishes the run dir),
- a written account of which failures our checks cannot see,
- a field mapping to the W3C CG v0.1 shape, or a stated reason we keep `negative_control` instead.
