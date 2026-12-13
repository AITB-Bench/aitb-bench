# AITB · Assurance Instrument Test Bench

[![ci](https://github.com/AITB-Bench/aitb-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/AITB-Bench/aitb-bench/actions/workflows/ci.yml)

**Make it fail first.**

AITB tests the instrument you use to judge — not the thing being judged.
Gates, checkers, judges, policy files, evidence bundles, promises written in documentation:
if it emits a pass/fail verdict, it can be put on this bench.

A green that has never been seen red is not treated as green.

> `instrument` here is metrological: a device that produces a reading.
> It is **not** the legal sense of "instrument" (a document / treaty).
>
> This bench is the engineering form of **Assayance** (试真法, TH-META-014), a five-test doctrine
> for assurance that can fail. Theory: https://github.com/zhaoxinghua09-cell/assayance
>
> AITB — an assurance bench, **run by an agent**, **refuted by humans**.

---

## What it does

One command runs every verifiable item on a line of work, writes an evidence bundle, and exits
non-zero when anything is absent.

```
aitb list                # available presets
aitb demo                # 3 checks, zero local paths, zero network: see a green
aitb selftest            # 4 checks, 3 of them negative controls: prints EXPECTED-RED, exits 0
aitb demo --strict       # SKIP / BLOCKED also count as not-passed (T2: absence reaches the exit code)
```

Every run lands in `runs/<timestamp>_<preset>/` containing:

| file | what it is |
|---|---|
| `run.json` | environment, counts, strictness |
| `verdicts.json` | one verdict per check, each with its reason |
| `report.md` | human-readable table |
| `snapshot.html` | single-page view |
| `manifest.json` | sha256 of the four above — so a run can be re-checked, not just believed |
| `progress.log` | every console line, flushed to disk as it happens — `tail -f` a long run instead of guessing whether it hung. Hashed into the manifest like the rest. |

## Install

Not on PyPI yet — install from the repository:

```
git clone https://github.com/AITB-Bench/aitb-bench
cd aitb-bench
pip install -e .
aitb demo
```

Or without cloning:

```
pip install "git+https://github.com/AITB-Bench/aitb-bench.git"
```

Python 3.9+. No dependencies. `aitb demo` needs no network and no local paths.

---
## Citation and feedback

**You do not need to ask us to cite, quote, or reuse this work.** Cite it, quote it, run it, build on it — no permission request is needed. Attribution in the usual form is appreciated: author, title, DOI or repository commit, and date. This repository is Apache-2.0; keep the licence notice. No other condition.

**引用、转载、复用，不必事先征得我们同意。** 直接引用、直接复用、直接跑、直接接着做，不用再来问。按通常格式署名即可。本仓为 Apache-2.0，保留许可证声明即可。除此之外没有任何条件。

Feedback: file an issue — bugs, questions, opinions, rerun receipts. Include runner, platform, commit, numbers, and a public address for the run. 有意见请开 issue，请附上运行环境、提交号和数字，并给出公开可查的地址。
---

## Four states, no fifth bucket

`PASS` / `FAIL` / `SKIP` / `BLOCKED`. A timeout is BLOCKED; a missing interpreter is SKIP; an
interpreter that is present but cannot execute is BLOCKED (not measured ≠ measured failing).
Neither is ever folded into PASS. Add `--strict` when the bench is used as a gate.

## Where the directory goes

By default, runs are written next to the package. If that location is not writable (installed
into site-packages), it falls back to `./runs`. Override with:

```
AITB_RUNS=/path/to/runs
AITB_PRESETS=/path/to/presets
```

`AITB_PRESETS` **adds** a search directory; it does not replace the built-in presets, so `aitb demo`
still resolves after you set it. Preset names are resolved in this order: `$AITB_PRESETS`, the
package's own `presets/`, then `./presets`. First match wins. If `AITB_PRESETS` points at something
that is not a directory, it is ignored with a warning — the built-in presets are still searched.

## Adding a check

A preset is JSON; checks live in data, not code:

```json
{"id": "vectors.diff-91", "type": "cmd", "cmd": "python diff_harness.py", "expect": "DIFF: PASS"}
```

- `expect` is a substring assertion, not fuzzy matching. No `expect` → exit code decides.
- `expect_status: "FAIL"` asserts that this check **must** fail. It is how a negative control is
  written into the record. Such checks are labelled `[NEG-CTRL]` in the console and `负控` in
  `report.md` / `snapshot.html`, so a reviewer can tell "designed to be red" from "broke".
  A red-as-designed check does **not** make the run fail: the run prints
  `EXPECTED-RED: N 条负控按设计变红` and the verdict is computed from real failures only.
  What turns the run red is a negative control that **fails to go red** (`negctl_violations > 0`) —
  a control that cannot fail is not a control. Before 2026-12-08 these two were conflated, which
  made `selftest` structurally unable to exit 0; the fix is `fail_real` in `aitb_bench/core.py`.
- `files` checks default to `min_size: 1`, so a zero-byte file never passes; write `min_size: 0`
  when an empty file is the point (`.gitkeep`), and a larger number when the file must carry content.
- `needs_network: true` marks online checks; `--offline` turns them into SKIP.
- Values may use `${VAR}` from the environment (`${AITB_RUNS}` etc.); expansion happens at preset
  load. Variables resolve from `config.local.json` first, then the environment; a name that resolves
  nowhere keeps its `${NAME}` placeholder and prints a warning once — it is never silently blanked.
- A preset may set `"max_seconds"` (default 900). Past that wall clock, the remaining checks are
  recorded `BLOCKED` ("not executed"), never `PASS` — a bench that hangs must not look green.
- `demo` and `selftest` are two presets running through the same code path — `selftest` is not a
  privileged self-test hook. That is deliberate: the negative controls have to survive the same
  runner that a stranger's preset goes through.

## What this does not do

- It does not decide whether something *should* be published. It shows whether it *can* be verified.
- It does not vouch for the subject's conclusions. A `DOCTRINE: 5/5` is a statement about the bench,
  not about what was measured.
- It does not fold skips into passes, by design.

Theory: Assayance, T1–T5 — negative control · absence must reach the exit code · the criterion is
itself under test · a description is a claim · a proxy is not an identity judgment.

License: Apache-2.0. The name AITB is not registered as a trademark; it is used as a source marker only.

## Two implementations, one division of labour (deliberately not merged)

AITB keeps two independent implementations of the reference verifier. They are not merged, and merging them would destroy the only property that makes them worth keeping:

- the **reference** implementation owns the verdict vocabulary (PASS / FAIL / INCONCLUSIVE) and every rule that decides which one applies;
- the **second** implementation owns nothing but recomputation: it re-derives bytes, hashes and paths with its own code, and is expected to disagree.

That disagreement is the instrument. A second implementation that shares code with the reference measures nothing; one that is asked to agree has been turned into a test of its author. So the two move separately, and `tools/oracle_check.py` records where they reach different checks by rule instead of forcing them to match.

Measured 2026-11-27: of 17 checks the hostile corpus exercises, the second implementation reaches 9 by rule (S1,S2,S3,S4,S5,S6,S7,S8,S12) and cannot reach 8 (S10,S11,S13,S14,S15,S16,S17,S18). The list is published, not tolerated.

## Negative vectors: a claim about signed tree size that you can refute

`vectors/size_binding_negative.json` holds 10 vectors built from real RFC 9942 inclusion receipts
whose **declared tree size has been altered** (doubled, halved, below the leaf index, or inflated
to the next power of two). None of them forges a leaf or a root; only the declared size changes.

```
python tools/run_negative_vectors.py        # exits 0 if all 10 are rejected, 1 if any is accepted
```

Why it matters: an inclusion receipt signs the leaf and the root, not the tree size. So the same
receipt can still verify under a different declared size — the size is a *declaration*, not a
commitment. How much room a receipt leaves depends on its own path length and index alignment,
not on a single constant. Three receipts measured on 2026-12-08:

| leaf index | true size | path length | largest accepted declared size | headroom |
|---|---|---|---|---|
| 1,000 | 4,163,431 | 22 | 4,194,304 | +0.74% |
| 1,957,644,045 | 4,159,096,707 | 32 | 4,294,967,296 | +3.27% |
| 4,037,192,312 | 4,159,096,719 | 31 | 4,160,749,568 | +0.04% |

**The upper bound is a ceiling, not a law.** The next power of two is the maximum a receipt can
reach; whether a given receipt reaches it depends on how far its path can carry the reduction. The same 10 vectors were
also run through `golang.org/x/mod/sumdb/tlog.CheckRecord` (a second implementation, different
author and language): rejected 10/10. The Go side is shipped as source in
`interop/go_recordcheck/`, so you can rebuild it rather than take a binary's word for it:

```
python tools/cross_check_two_impls.py     # prints A/B per vector, must say AGREE (or SKIP if no go)
```

Scope, stated on purpose: these vectors test whether a verifier treats the declared size as
trusted input. They do not test signature validity, log inclusion policy, or whether the log ever
committed to that size.

## Presets in this repository

Four presets ship here — `demo`, `selftest`, `w3c-aiam`, `w3c-aiam-review`. The working tree used to
develop this bench carries ~48 presets for internal lines of work; they are **not** published, because
a preset that depends on unpublished inputs is not reproducible by anyone else. Published presets are
the ones that run with zero local paths and zero private data. If you want one of the others, ask in
an issue and it will be reduced to something a stranger can run.

## Verifying the build provenance

The SLSA provenance published with each release can be checked without trusting the publisher:

```bash
python tools/slsa-verify/verify_provenance.py \
  --file subject.zip --repo AITB-Bench/aitb-bench --bundle attestations.json \
  --root-cache trusted_root.json --expect-commit <40-hex> \
  --expect-source-ref refs/heads/main
```

Standard library plus `cryptography`; no GitHub account needed. To rerun the offline controls
against the frozen vector: `python tools/slsa-verify/selftest_negative.py` → `13 cases, 0 mismatched`.

Four points are settled deliberately, following
[slsa-framework/slsa#1697](https://github.com/slsa-framework/slsa/discussions/1697):

1. **The source ref is checked separately from the commit.** A tag can point at a commit that was
   built from a branch. In the `evidence-20261127b` release the tag points at `a017be1` while the
   bundle asserts `refs/heads/main`, so expecting the tag ref fails on purpose. The honest claim
   for that release is "the archive came from commit a017be1", not "the tag push triggered the
   build".
2. **The release timestamp is not a security boundary.** It is reported as an internal consistency
   check (`is_security_boundary: false`), because the publisher chooses when a release is published.
3. **A VSA is not checked.** One signed by the same workflow is the publisher attesting to itself.
4. **Transparency-log witness cosigning is not checked.** It adds split-view resistance only, and
   `gh attestation verify` does not require it either.

Both exclusions are printed in `excluded_checks`, so a missing check is never read as a passed one.
