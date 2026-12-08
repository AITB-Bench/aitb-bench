# Second implementation of the same check (Go)

`main.go` recomputes an RFC 9162 inclusion proof with `golang.org/x/mod/sumdb/tlog` — the package
Go itself uses for the checksum database. It shares no code with AITB's Python reducer.

The point is not that this implementation is authoritative. It is that the claim *"these 10 vectors
are rejected"* must not rest on the reducer that ships alongside them. Two reductions, two authors,
two languages, one verdict — that is the smallest unit of evidence that is not self-certification.

## Run it

```
cd interop/go_recordcheck
GOSUMDB=off GOFLAGS=-mod=mod go build -o go_recordcheck .
echo '{"index":1000,"leafHash":"<64 hex>","size":4163431,"root":"<64 hex>","hashes":["<64 hex>", ...]}' | ./go_recordcheck
# {"accepted":false,"err":"invalid transparency proof"}
```

Exit code: `0` verified · `1` rejected · `2` bad input.

To compare both implementations over the whole vector set, from the repository root:

```
python tools/cross_check_two_impls.py
```

It prints one line per vector with A (this repository's reducer) and B (this binary) and reports
`AGREE` / `DISAGREE`. If `go` is not installed it prints `SKIP` and exits 2 — a SKIP is not a pass,
and the script says so rather than returning green.

Measured 2026-12-08, both implementations, all 10 vectors: **rejected 10/10, VERDICT AGREE**.

## Scope

This checks whether a verifier treats the *declared* tree size as trusted input. It says nothing
about signature validity, log inclusion policy, or whether the log ever committed to that size.