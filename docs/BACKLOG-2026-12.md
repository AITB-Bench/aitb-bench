# Backlog: three checks this bench does not have yet (2026-12-13, updated 19:5x)

Each item comes from a published work that does something this bench does not, and each one is
written so it can be accepted or refused on a command, not on an opinion.

Status as of 2026-12-13 night: **item 2 is implemented** (PR #20, `main` `ea865d9d`, workflow
`harness-sensitivity` green); items 1 and 3 are still open.

## 1. What a non-capable exploit scores

Source: *Can You Trust Your Own Eval?* (Zenodo, 2026-08, doi `10.5281/zenodo.20736880`) — a deliberately
non-capable exploit captures all attainable score on a leaky harness, and output separation ("sealing")
drives it back to the non-capable floor.

What we would add: a run in which the instrument is replaced by one that always prints PASS, over the
same checks. Acceptance:

- the exploit's score is at or near the floor we name in advance, and **never** equal to the real
  instrument's score;
- if the exploit ever matches the real score, the run is NOT-GREEN and the message says which check
  failed to separate them.

Why it is not the same as `external-broken`: that preset proves *one* known-bad case turns red. This one
measures how much a rubber stamp can collect across the whole set — the number, not the single red.

## 2. Harness sensitivity: same input, two read paths

**Status: implemented.** `aitb_bench/probes/cwd_sensitivity.py` runs one script under two working
directories and prints `IDENTICAL` / `DIFFERENT`; `presets/harness-sensitivity.json` checks the stand-in
instrument must be identical and, as the negative control, that `examples/instrument/cwd_printer.py`
must be reported different; `.github/workflows/harness-sensitivity.yml` asserts both, and then swaps in a
probe that always says `IDENTICAL` and asserts the run goes red.

Source: *OfficeQA* harness study (arXiv `2609.18366`) — at a fixed model, harness-controlled choices
(search, evidence handling, computation, formatting) move the score.

Acceptance (as asserted by the workflow):

- two paths, one verdict per check; any disagreement is listed by check id with both observations;
- a check that cannot be run under the second path is reported as `not_compared`, never as agreement;
- a probe that cannot say "different" turns the run red.

Honest limit: this measures a single script invocation's path sensitivity, not a whole benchmark run's
sensitivity to every harness choice.

## 3. A four-column claim shape

Source: the benchmark/claim/tested-condition/verifier-input table in arXiv `2609.34232`.

What we would add: every verdict carries `claim`, `tested_condition`, `metric`, `verifier_input`, so a
reader can see what a green actually measured. Acceptance:

- every existing verdict maps to the four columns without loss, or is listed as `unmappable` with the
  reason;
- `verifier_input` is a hash or a path, not a description.

## Not in scope

- A sandbox. The bench tests instruments, not agent environments; a sandbox here would be a second product.
- A model leaderboard. Nothing in these three items needs third-party models to be run by us.
