# Put your instrument on this bench

This page is for the case where the thing that emits verdicts is *yours*, not ours.
The bench does not need your code, a login, or a network path: it needs two commands.

## The contract

Your instrument must be one command that:

1. writes **one marker line** to stdout when it passes, and
2. exits **non-zero** when it fails.

Then you give the bench two invocations of it:

| what | command | what the bench expects |
|---|---|---|
| a case that must pass | `your-instrument --fixture good` | exit 0, marker line present |
| a case you know is **wrong** | `your-instrument --fixture bad` | exit non-zero |

The second row is the whole point. It is declared `expect_status: FAIL`: if your
instrument passes the known-bad case, the bench records `negctl_violation` and the
run is **NOT-GREEN**. A green that has never been seen red is not treated as green.

## Three steps

1. Copy `aitb_bench/presets/external-demo.json` to `my-instrument.json`.
2. Replace the two `cmd` lines with your two invocations; put your marker text in `expect`.
3. Run it:

```
aitb my-instrument
```

You should see one `[PASS]` line and one `[FAIL][NEG-CTRL]` line, then
`EXPECTED-RED: 1 条负控按设计变红` and `VERDICT: PASS`.

## What this proves, and what it does not

Proves: your instrument can produce a red, on a case you named in advance, in a run
someone else can re-run from the run directory (`runs/<timestamp>_my-instrument/`,
with `manifest.json` hashing every file).

Does **not** prove: that your instrument is *correct* on cases you did not name, that
your "known-bad" case is really bad, or that the marker means what you say it means.
Those need a second party, which is what `claims/outside_receipts.jsonl` exists for
in the repository that publishes receipts — not here.

## Why the broken example is in this repository

`examples/instrument/instrument_broken.py` always prints PASS.
`presets/external-broken.json` points both checks at it, and CI asserts that this run
**exits non-zero** with `negctl_violations=1`. If that assertion ever passes, the bench
has stopped being able to tell an instrument from a rubber stamp.
