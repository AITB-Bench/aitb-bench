# slsa-verify — check a GitHub artifact attestation without trusting the publisher

A small verifier for GitHub Actions build provenance. Dependencies: Python 3.9+ and
`cryptography`. No `gh`, no GitHub account, no network at verify time (the trust root can be
pinned to a file).

```bash
pip install cryptography

python verify_provenance.py \
  --file  my-artifact.zip \
  --repo  owner/name \
  --bundle attestations.json \
  --root-cache trusted_root.json \
  --expect-commit <40-hex> \
  --expect-source-ref refs/heads/main
```

Exit code is `0` on PASS, `1` on FAIL, `2` on bad input. Output is JSON: one `checks[]` entry per
check with `PASS` / `FAIL` / `SKIP`, plus `excluded_checks[]` naming what is deliberately *not*
checked and why. A skipped check never reads as a passed one.

Reproduce the bundled case, including the twelve negative controls:

```bash
python selftest_negative.py     # 13 cases, 0 mismatched
```

## What it proves

That **this exact file digest** was the subject of a statement that was

1. signed (DSSE) by the key in a Fulcio certificate,
2. chained to a certificate authority in the Sigstore trust root you pinned,
3. issued to the workflow identity you expected (SAN, plus the certificate's own source
   repository / ref / issuer extensions), and
4. included in a Rekor tree whose checkpoint the log operator signed, with the root
   recomputed from the leaf, and the log time inside the certificate's validity window.

If you pass `--expect-commit` / `--expect-source-ref`, it also proves the claimed commit and
the claimed source ref are the ones you asked for.

## What it does not prove

That the build ran correctly, that the artifact behaves as claimed, that the source is good, or
that the ref *caused* the build. A tag pointing at a commit is not evidence that pushing the tag
triggered the build — see the `source_ref` check below.

## Checks

| id | proves | does not prove |
| --- | --- | --- |
| `subject_digest` | the file you have is the file the statement names (`sha256` or `sha512`) | that the file is safe |
| `dsse_signature` | the statement was signed by the certificate's key | who authored the statement |
| `certificate_chain` | the leaf chains to a CA in your trust root | that the CA is the only issuer in the world |
| `certificate_eku` | the leaf is a code-signing certificate | — |
| `certificate_identity` | the SAN is the workflow you expected (exact, regex, or reusable-workflow form) | that the workflow is well written |
| `certificate_valid_at_log_time` | the certificate was valid at the moment the log accepted the entry | — |
| `checkpoint_signature` | the log operator signed this tree state | that the operator showed everyone the same tree (see `excluded_checks`) |
| `merkle_inclusion` | the entry is inside that signed tree, recomputed from the leaf | — |
| `commit_binding` | the resolved source commit is the one you expected | that the commit triggered the build |
| `source_ref_internal_agreement` | predicate, SAN and certificate agree on one ref | — |
| `source_ref` | the asserted ref is the one you expected | that the ref caused the build |
| `oidc_issuer` | Fulcio recorded the expected OIDC issuer | — |
| `certificate_source_repository` | the certificate names the repository you expected | — |
| `trusted_root_pin` | the trust root is the exact file you pinned | that the root is honest |
| `ordering_consistency` | the attestation was logged before the release that ships it | **nothing security-relevant** — see below |

`--digest-alg sha512` handles producers that bind with sha512 only (npm-style subjects).

## Two decisions worth reading

### `source_ref` is a check of its own, not a footnote on `commit_binding`

A tag can point at a commit that was built from a branch. In that case the provenance asserts the
*branch* ref, the commit matches, and a verifier that only checks the commit will happily confirm
a build you cannot attribute to the tag.

This is not hypothetical. On `evidence-20261127b` the tag points at `a017be1`, the bundle asserts
`refs/heads/main`, and:

```
$ gh attestation verify subject.zip --repo LGD-Eval/evaluation-protocol \
    --source-ref refs/tags/evidence-20261127b
Error: expected SourceRepositoryRef to be refs/tags/evidence-20261127b, got refs/heads/main
```

So the honest claim for that release is "the archive came from commit a017be1", not "the tag push
triggered the build". `verify_provenance.py` reports the asserted ref from three independent
places (predicate `workflow.ref`, the SAN suffix, the certificate's source-repository-ref
extension) and requires them to agree before comparing against `--expect-source-ref`.

### The release timestamp is not a security boundary

`ordering_consistency` compares Rekor `integratedTime` with the release publish time. The
publisher chooses when a release is published, so this cannot bind anything the publisher could
not also choose; the subject digest is what ties the file to the statement. It is kept as an
internal consistency check only — an inverted order means the evidence does not line up with the
release it ships in. Note that inverting it also pushes the log time outside the certificate
validity window, so `certificate_valid_at_log_time` fails too (control N9 in the self-test).

## Deliberately not checked

Reported in `output.excluded_checks` so that silence is never mistaken for coverage.

- **VSA (Verification Summary Attestation).** A VSA is a statement that some verifier already
  accepted this provenance, not a check on the bundle. One signed by the same workflow is the
  publisher attesting to itself and adds nothing for a party that does not trust the publisher.
  Only a VSA from a *different* party adds anything, and then that party is what you trust.
- **Transparency-log witness cosigning.** A single operator-signed checkpoint plus an inclusion
  proof answers "is this entry in the tree that operator signed", not "is there only one tree".
  Witnesses add split-view resistance only, and `gh attestation verify` does not require them
  either. Add witnesses if you do not trust the log operator to sign one consistent view.

Both were raised and settled in
[slsa-framework/slsa#1697](https://github.com/slsa-framework/slsa/discussions/1697) (accepted
answer, 2026-12-13).

## How this compares

| capability | this tool | `gh attestation verify` | `slsa-verifier` |
| --- | --- | --- | --- |
| no GitHub account needed | yes | no | yes |
| DSSE + Fulcio chain to a pinned root | yes | yes (`--custom-trusted-root`) | yes |
| certificate identity, exact / regex / reusable workflow | yes | yes (`--cert-identity`, `--cert-identity-regex`) | builder identity only |
| `--source-ref` as its own check | yes | yes (verified: it rejects a tag ref) | yes (source URI + ref) |
| `sha512` subject digests | yes | yes (`--digest-alg`) | not evaluated here |
| deny self-hosted runners | yes (`--deny-self-hosted`) | yes (`--deny-self-hosted-runners`) | not evaluated here |
| certificate valid at log time | yes | not documented in the 2.49 man page | not evaluated here |
| Fulcio extension cross-check (issuer, source repo, ref) | yes | not documented | not evaluated here |
| treats release time as a security property | no, and says why | n/a | n/a |
| prints what it deliberately does not check | yes | no | no |

Cells marked "not evaluated here" are exactly that: I did not test those tools for that
capability, and a guess would be worse than a gap.

The point of the last row is not modesty: a verifier that silently omits a check is
indistinguishable from one that passed it.

## Vectors

`vectors/` holds one real, self-contained case so the self-test runs offline:

| file | what it is |
| --- | --- |
| `subject.zip` | the `evaluation-protocol` source archive from `evidence-20261127b` |
| `evaluation-protocol.attestations.json` | the attestation GitHub returned for its `sha256` |
| `trusted_root.json` | the Sigstore trust root used at verify time (pin it by sha256) |
| `MANIFEST.json` | sha256 of each file, plus the release, commit and Rekor log index |

## Limits

- Reuses one trust store; it does not walk TUF metadata to a root of trust. Pin it with
  `--root-sha256` if you need to exclude a swapped root.
- `certificate_chain` verifies the leaf against the trust store's CA certificates. It does not
  build a general X.509 path in the presence of unrelated intermediates.
- A skipped check (`SKIP`) means the input did not carry what the check needs. The verdict is not
  downgraded by a SKIP, so read `checks[]` if your policy needs those fields.
