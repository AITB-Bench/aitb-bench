# Backlog: three checks this bench does not have yet (2026-12-13)

Each item comes from a published work that does something this bench does not, and each one is
written so it can be accepted or refused on a command, not on an opinion. None of them is
implemented here.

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

Source: *OfficeQA* harness study (arXiv `2609.18366`) — at a fixed model, harness-controlled choices
(search, evidence handling, computation, formatting) move the score.

What we would add: every check is run twice, once with a relative working directory and once with an
absolute one (and once with/without an inherited environment variable), and the two verdicts must agree.
Acceptance:

- two paths, one verdict per check; any disagreement is listed by check id with both observations;
- a check that cannot be run under the second path is reported as `not_compared`, never as agreement.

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
