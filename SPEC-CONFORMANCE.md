# Conformance to `draft-zhang-audit-record-limits-00` §6

Source: [draft-zhang-audit-record-limits-00](https://www.ietf.org/archive/id/draft-zhang-audit-record-limits-00.txt)
(K. Zhang, Tersign; 2026-10-27), Section 6 "Verifier Results". Retrieved 2026-12-08.

This page reports what this bench does and does not meet against the six requirements of that
section. It is written against the text as published, not against an earlier draft, and the status
of each item is tied to a line of code or a test that a reader can run. Where an item is not met,
it says so; a conformance page that lists only passes is a claim, not a result.

Counts as of commit `38b8a1d5c138` + this change: **MET 2 · PARTIAL 2 · NOT MET 2**.

| # | Requirement (abridged) | Status | Where |
|---|---|---|---|
| 1 | Report each checked property separately; a summary verdict must state what it covers and what it does not | MET | `aitb_bench/core.py`, the `COVERAGE:` / `NOT-COVERED:` lines printed after every verdict |
| 2 | Report every field that no checked signature or commitment binds as unauthenticated, list them, and do not use them to support a property | **NOT MET** | — |
| 3 | Report authorship as self-asserted when the key or identity comes from the presented material | **NOT MET** | — |
| 4 | A check that was not performed must be reported as not performed; it must not be reported as passed | MET | `VERDICTS = ("PASS","FAIL","SKIP","BLOCKED")`; green requires `BLOCKED == 0` (`SKIP == 0` under `--strict`); the broken-control preset must exit 1 with `negctl_violations=1` |
| 5 | A result should identify the external state each check depended on, and when it was read | PARTIAL | run start/end times and HTTP status codes are kept; there is no per-check mapping to the external state it read |
| 6 | Do not report a check of records as establishing that the recorded content is true | PARTIAL | README states the bench does not judge content; the verdict output does not repeat it and nothing prevents a reader from taking `PASS` as "true" |

## Item 1, in detail

Before this change the summary line was:

```
VERDICT: PASS (fail_real=0, fail_expected=3, blocked=0, negctl_violations=0)
```

It reports counts, not scope. A reader could take that `PASS` as covering content authenticity and
signer identity, neither of which any check here touches. The verdict output now also carries:

```
COVERAGE: checked cmd, files
NOT-COVERED: whether the recorded content is true; who signed (authorship not resolved); when external state was read
```

The second line is the part that matters. It is produced by the same code path that decides the
verdict, so it cannot drift from it, and it is printed on failure as well as on success.

## Items 2 and 3, in detail

Both are **not met**, and item 2 is the uncomfortable one: this repository's whole line of
measurement concerns a field outside the signature. In an RFC 9942 inclusion receipt the declared
tree size is not covered by the signature, and the same receipt reduces to the same root under a
range of declared sizes (see `vectors/`). By requirement 2 that field must be reported as
unauthenticated and listed as such. This bench has no notion of an unauthenticated field at all, so
it cannot report one.

Writing "N/A" here would be the wrong move. Requirement 3 requires a *report*; not reporting
authorship is not the same as declaring it inapplicable, and the summary verdict does not declare
it, which is exactly the gap requirement 1 closes.

## How to reproduce

```
python -c "import sys;from aitb_bench.core import main;sys.exit(main())" selftest
python -c "import sys;from aitb_bench.core import main;sys.exit(main())" selftest_broken_control
```

The first exits 0 and prints `EXPECTED-RED` plus the two coverage lines; the second exits 1 with
`negctl_violations=1`, which is the bench demonstrating it can still go red.

## What would move 2, 3, 5 and 6

- 2: a `unauthenticated` list per verdict, populated by each check type with the fields it did not
  bind, and a rule that a property may not be supported by a field on that list.
- 3: either an authorship property that is reported, or an explicit declaration in every summary
  verdict that authorship is out of scope.
- 5: per-check record of `{external_state, source, read_at}` rather than run-level timestamps.
- 6: the not-a-truth-claim sentence printed by the verdict path itself, not only written in prose.

None of these are done here. They are listed so that the next reader does not have to guess which
part of this page is aspiration.