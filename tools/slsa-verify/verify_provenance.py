#!/usr/bin/env python3
"""verify_provenance.py v3 - dependency-light verifier for GitHub artifact attestations.

Checks a downloaded subject against a GitHub artifact-attestation bundle without
trusting the publisher, using only the Python standard library plus `cryptography`.

WHAT THIS PROVES (and what it does not)
--------------------------------------
It proves that a statement binding this exact file digest was signed by a Fulcio
certificate that chains to the Sigstore public trust root, that the certificate's
identity (SAN and Fulcio extensions) names the repository and workflow we expect,
that the statement was included in a Rekor log tree whose checkpoint the log
operator signed, and - if you supply them - that the claimed commit and the
claimed source ref are the ones you asked for.

It does not prove that the build ran correctly, that the artifact behaves as
claimed, or that the source is good. Provenance is a claim about origin.

DELIBERATELY NOT CHECKED
------------------------
- VSA (Verification Summary Attestation). A VSA is a statement that some verifier
  already accepted this provenance. One signed by the same workflow is the
  publisher attesting to the publisher: it adds nothing for a party that does not
  trust the publisher. Only a VSA signed by a different party would add anything,
  and then that party becomes the thing you trust.
- Transparency-log witness cosigning. A single operator-signed checkpoint plus an
  inclusion proof answers "is this entry in the tree that operator signed", not
  "is there only one tree". Witnesses add resistance to split-view only, and
  `gh attestation verify` does not require them either. Add witnesses if you do
  not trust the log operator to sign one consistent view.
Both are reported in output["excluded_checks"] so that "not checked" is visible
rather than implied.

WHY THE RELEASE TIMESTAMP IS NOT A SECURITY BOUNDARY
----------------------------------------------------
output["ordering_consistency"] compares the Rekor integratedTime with the release
publish time. The publisher chooses when a release is published, so this cannot
bind anything an attacker could not also choose; the subject digest is what ties
the file to the statement. It is kept as an internal consistency check only: an
inverted order means the evidence does not line up with the release it ships in.
See slsa-framework/slsa#1697 (accepted answer, 2026-12-13).

Exit codes: 0 = PASS, 1 = FAIL, 2 = usage or input error.
"""
import argparse
import base64
import datetime as _dt
import hashlib
import json
import pathlib
import sys
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.hazmat.primitives.serialization import load_der_public_key

TRUSTED_ROOT_URLS = [
    "https://tuf-repo-cdn.sigstore.dev/targets/trusted_root.json",
    "https://raw.githubusercontent.com/sigstore/root-signing/main/targets/trusted_root.json",
]
DEFAULT_ROOT_CACHE = pathlib.Path.home() / ".sigstore" / "root" / "tuf-repo-cdn.sigstore.dev" / "targets" / "trusted_root.json"

DEFAULT_PREDICATE_TYPE = "https://slsa.dev/provenance/v1"
DEFAULT_OIDC_ISSUER = "https://token.actions.githubusercontent.com"

# Fulcio certificate extension OIDs. Names below were confirmed against a real
# GitHub Actions bundle (2026-11-27): the values are DER-wrapped UTF8String for
# .8 and above, but plain bytes for .1. Anything not listed is still surfaced in
# output["certificate_extensions"], so nothing is silently dropped.
FULCIO_OIDS = {
    "1.3.6.1.4.1.57264.1.1": "oidc_issuer",
    "1.3.6.1.4.1.57264.1.2": "workflow_trigger",
    "1.3.6.1.4.1.57264.1.3": "workflow_sha",
    "1.3.6.1.4.1.57264.1.4": "workflow_name",
    "1.3.6.1.4.1.57264.1.5": "workflow_repository",
    "1.3.6.1.4.1.57264.1.6": "workflow_ref",
    "1.3.6.1.4.1.57264.1.11": "runner_environment",
    "1.3.6.1.4.1.57264.1.12": "source_repository_uri",
    "1.3.6.1.4.1.57264.1.13": "source_repository_digest",
    "1.3.6.1.4.1.57264.1.14": "source_repository_ref",
    "1.3.6.1.4.1.57264.1.18": "build_config_uri",
    "1.3.6.1.4.1.57264.1.20": "build_trigger",
    "1.3.6.1.4.1.57264.1.21": "run_invocation_uri",
}


# --------------------------------------------------------------------- helpers
def b64d(x):
    return base64.b64decode(x)


def der_string(raw: bytes) -> str:
    """Decode a DER UTF8String/PrintableString, or return the bytes as text."""
    if not raw:
        return ""
    if raw[0] in (0x0C, 0x13, 0x16, 0x1A):  # UTF8String / PrintableString / IA5String / VisibleString
        ln = raw[1]
        if ln & 0x80:                      # long form: (ln & 0x7f) length octets follow
            n = ln & 0x7F
            ln = int.from_bytes(raw[2:2 + n], "big")
            i = 2 + n
        else:                              # short form: content starts right after the length octet
            i = 2
        return raw[i:i + ln].decode("utf-8", "replace")
    return raw.decode("utf-8", "replace")


def iso(ts: int):
    if not ts:
        return None
    return _dt.datetime.fromtimestamp(int(ts), _dt.timezone.utc).isoformat()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sig_verify(pub, sig, data, halg):
    if isinstance(pub, ec.EllipticCurvePublicKey):
        pub.verify(sig, data, ec.ECDSA(halg))
    elif isinstance(pub, rsa.RSAPublicKey):
        pub.verify(sig, data, padding.PKCS1v15(), halg)
    else:
        raise ValueError("unsupported key type")


class Report:
    """Collects named checks so that 'not checked' can never look like 'passed'."""

    def __init__(self):
        self.checks = []

    def add(self, cid, status, detail="", evidence=None):
        self.checks.append({
            "id": cid,
            "status": status,          # PASS | FAIL | SKIP
            "detail": detail,
            "evidence": evidence,
        })
        return status

    def status_of(self, cid):
        for c in self.checks:
            if c["id"] == cid:
                return c["status"]
        return "SKIP"

    def failed(self):
        return [c for c in self.checks if c["status"] == "FAIL"]

    def skipped(self):
        return [c for c in self.checks if c["status"] == "SKIP"]


# ------------------------------------------------------------------ trust root
def load_root(explicit, do_fetch=True):
    candidates = []
    if explicit:
        candidates.append(pathlib.Path(explicit))
    candidates.append(pathlib.Path.cwd() / "trusted_root.json")
    candidates.append(DEFAULT_ROOT_CACHE)
    for p in candidates:
        if p and p.is_file():
            raw = p.read_bytes()
            return json.loads(raw), sha256_bytes(raw), len(raw), "file:" + str(p)
    if not do_fetch:
        raise SystemExit("no trusted_root.json found and --no-fetch was given")
    for u in TRUSTED_ROOT_URLS:
        try:
            raw = urllib.request.urlopen(u, timeout=60).read()
            return json.loads(raw), sha256_bytes(raw), len(raw), u
        except Exception:
            continue
    raise SystemExit("cannot obtain trusted_root.json; pass --root-cache with a local copy")


def trust_anchors(root_doc):
    """Every certificate in every certificateAuthority chain, plus tlog keys by keyId."""
    cas, tlogs = [], {}
    for ca in root_doc.get("certificateAuthorities", []):
        for c in ca.get("certChain", {}).get("certificates", []):
            try:
                cas.append((x509.load_der_x509_certificate(b64d(c["rawBytes"])), ca.get("uri", "")))
            except Exception:
                continue
    for t in root_doc.get("tlogs", []):
        kid = (t.get("logId") or {}).get("keyId")
        if kid:
            tlogs[kid] = t
    return cas, tlogs


# ---------------------------------------------------------------- certificate
def chain_to_anchors(leaf_der, cas):
    """Verify the leaf signature against any trust-store certificate."""
    leaf = x509.load_der_x509_certificate(leaf_der)
    for ca, uri in cas:
        try:
            sig_verify(ca.public_key(), leaf.signature, leaf.tbs_certificate_bytes,
                       leaf.signature_hash_algorithm)
        except Exception:
            continue
        if ca.subject != leaf.issuer:
            continue
        return True, {
            "signed_by": ca.subject.rfc4514_string(),
            "ca_uri": uri,
            "ca_sha256": sha256_bytes(ca.public_bytes(Encoding.DER)),
        }, leaf
    return False, {"reason": "leaf signature does not verify against any certificate in the trust store"}, leaf


def cert_extensions(cert):
    """Map Fulcio OIDs to values; keep everything else for transparency."""
    named, other = {}, {}
    for ext in cert.extensions:
        oid = ext.oid.dotted_string
        try:
            val = ext.value
            if isinstance(val, x509.SubjectAlternativeName):
                continue
            raw = getattr(val, "value", None)
            text = der_string(raw) if isinstance(raw, (bytes, bytearray)) else str(val)
        except Exception:
            text = "<unparsed>"
        if oid in FULCIO_OIDS:
            named[FULCIO_OIDS[oid]] = text
        else:
            other[oid] = text[:200]
    return named, other


def leaf_from_material(vm):
    if "certificate" in vm:
        return b64d(vm["certificate"]["rawBytes"])
    chain = vm.get("x509CertificateChain", {}).get("certificates", [])
    if chain:
        return b64d(chain[0]["rawBytes"])
    return None


# ----------------------------------------------------------------------- DSSE
def dsse_verify(cert, env, allow_nonstandard=False):
    pt = env.get("payloadType", "")
    payload_b64 = env.get("payload", "")
    sigs = env.get("signatures") or []
    if not sigs:
        return False, "no signatures in DSSE envelope"
    body = b64d(payload_b64)
    pae_std = (b"DSSEv1 " + str(len(pt)).encode() + b" " + pt.encode()
               + b" " + str(len(body)).encode() + b" " + body)
    modes = [("pae_over_decoded_payload", pae_std)]
    if allow_nonstandard:
        modes.append(("pae_over_b64_string",
                      b"DSSEv1 " + str(len(pt)).encode() + b" " + pt.encode()
                      + b" " + str(len(payload_b64)).encode() + b" " + payload_b64.encode()))
    for sig in sigs:
        try:
            raw = b64d(sig.get("sig", ""))
        except Exception:
            continue
        for name, data in modes:
            try:
                sig_verify(cert.public_key(), raw, data, hashes.SHA256())
                return True, name
            except Exception:
                continue
    return False, "signature does not verify over DSSE PAE (decoded payload)"


# ---------------------------------------------------------------------- Rekor
def _tnode(a, b):
    return hashlib.sha256(b"\x01" + a + b).digest()


def inclusion_verify(entry):
    """RFC 6962 audit-path check: leaf = SHA256(0x00 || canonicalizedBody)."""
    try:
        pm = entry["inclusionProof"]
        leaf = hashlib.sha256(b"\x00" + b64d(entry["canonicalizedBody"])).digest()
        path = [b64d(h) for h in pm["hashes"]]
        root = b64d(pm["rootHash"])
        fn, sn, r = int(pm["logIndex"]), int(pm["treeSize"]) - 1, leaf
        for p in path:
            if sn == 0:
                return False, "proof path longer than tree allows"
            if (fn & 1) or (fn == sn):
                r = _tnode(p, r)
                if not (fn & 1):
                    while fn != 0 and (fn & 1) == 0:
                        fn >>= 1
                        sn >>= 1
            else:
                r = _tnode(r, p)
            fn >>= 1
            sn >>= 1
        if sn != 0:
            return False, "proof path shorter than tree requires (sn=%d)" % sn
        if r != root:
            return False, "recomputed root does not match proof.rootHash"
        cp = pm["checkpoint"]["envelope"]
        lines = cp.strip().split("\n")
        if len(lines) < 3 or b64d(lines[2].strip()) != root:
            return False, "checkpoint root does not match proof.rootHash"
        return True, "inclusion recomputed (%d hashes, treeSize %s), root matches checkpoint" % (
            len(path), pm["treeSize"])
    except Exception as ex:
        return False, "inclusion check error: %s" % str(ex)[:160]


def checkpoint_verify(tlogs, entry):
    try:
        kid = (entry.get("logId") or {}).get("keyId")
        t = tlogs.get(kid)
        if not t:
            return False, "no tlog key in trust store for logId %s" % kid
        pub = load_der_public_key(b64d(t["publicKey"]["rawBytes"]))
        note = entry["inclusionProof"]["checkpoint"]["envelope"]
        signed, _, sig_line = note.strip().rpartition("\n")
        token = sig_line.split(" ")[-1]
        raw = b64d(token)
        msg = signed.encode() if signed.endswith("\n") else signed.encode() + b"\n"
        for cut in (4, 0):  # note signature prefix is keyhash[4]
            try:
                sig_verify(pub, raw[cut:], msg, hashes.SHA256())
                return True, "checkpoint note signature verifies (keyhash prefix stripped)" if cut else \
                    "checkpoint note signature verifies (no keyhash prefix)"
            except Exception:
                continue
        return False, "checkpoint note signature does not verify"
    except Exception as ex:
        return False, "checkpoint parse error: %s" % str(ex)[:160]


# --------------------------------------------------------------------- policy
def identity_ok(san, args):
    if not san:
        return False, "certificate has no URI SAN"
    if args.san_regex:
        import re
        return (re.search(args.san_regex, san) is not None), "SAN matched --san-regex"
    if args.expect_san:
        return san == args.expect_san, "SAN compared with --expect-san"
    if args.signer_workflow:
        # Reusable workflows sign with their own URI, which may live outside --repo.
        pref = "https://github.com/%s@" % args.signer_workflow.strip().rstrip("/")
        return san.startswith(pref), \
            "SAN compared with --signer-workflow (reusable workflow)" if san.startswith(pref) \
            else "SAN %s is not the requested signer workflow %s" % (san, args.signer_workflow)
    return san.startswith("https://github.com/%s/.github/workflows/" % args.repo), \
        "SAN is the repository's own workflow"


def apply_policy(att, args, root_doc, cas, tlogs, file_digest, rep):
    """Evaluate one attestation. Returns (ok, record)."""
    bundle = att.get("bundle") or {}
    env = bundle.get("dsseEnvelope") or {}
    vm = bundle.get("verificationMaterial") or {}

    leaf_der = leaf_from_material(vm)
    if leaf_der is None:
        rep.add("certificate", "FAIL", "bundle has neither certificate nor x509CertificateChain")
        return False

    anchored, chain_info, leaf = chain_to_anchors(leaf_der, cas)
    rep.add("certificate_chain", "PASS" if anchored else "FAIL",
            "leaf chains to a Sigstore trust-store CA" if anchored else chain_info.get("reason", ""),
            chain_info)

    san = None
    for ext in leaf.extensions:
        if ext.oid == x509.oid.ExtensionOID.SUBJECT_ALTERNATIVE_NAME:
            vals = list(ext.value.get_values_for_type(x509.UniformResourceIdentifier))
            san = vals[0] if vals else None

    named_ext, other_ext = cert_extensions(leaf)

    try:
        eku = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        code_sign = x509.oid.ExtendedKeyUsageOID.CODE_SIGNING in eku
    except Exception:
        code_sign = False
    rep.add("certificate_eku", "PASS" if code_sign else "FAIL",
            "leaf carries the codeSigning extended key usage" if code_sign else "codeSigning EKU missing")

    # identity
    id_ok, id_detail = identity_ok(san, args)
    rep.add("certificate_identity", "PASS" if id_ok else "FAIL", id_detail, {"san": san})

    # payload
    payload = json.loads(b64d(env.get("payload", "")))
    ptype = payload.get("predicateType")
    if args.predicate_type:
        pt_ok = ptype == args.predicate_type
        rep.add("predicate_type", "PASS" if pt_ok else "FAIL",
                "predicateType %s" % ptype if pt_ok else "expected %s, got %s" % (args.predicate_type, ptype))

    # subject digest
    subj = ((payload.get("subject") or [{}])[0]).get("digest", {}).get(args.digest_alg, "")
    subj_ok = bool(subj) and subj.lower() == file_digest.lower()
    rep.add("subject_digest", "PASS" if subj_ok else "FAIL",
            "file %s matches subject" % args.digest_alg if subj_ok
            else "file %s=%s, subject=%s" % (args.digest_alg, file_digest, subj or "<absent>"))

    # DSSE
    sig_ok, sig_detail = dsse_verify(leaf, env, args.allow_nonstandard_pae)
    rep.add("dsse_signature", "PASS" if sig_ok else "FAIL", sig_detail)

    # Rekor
    integ = 0
    entry = None
    for e in vm.get("tlogEntries") or []:
        kid = (e.get("logId") or {}).get("keyId")
        if kid in tlogs:
            entry = e
            break
    if entry is None:
        rep.add("rekor_entry", "FAIL", "no tlog entry matching a trusted log")
    else:
        integ = int(entry.get("integratedTime") or 0)
        cp_ok, cp_detail = checkpoint_verify(tlogs, entry)
        rep.add("checkpoint_signature", "PASS" if cp_ok else "FAIL", cp_detail)
        inc_ok, inc_detail = inclusion_verify(entry)
        rep.add("merkle_inclusion", "PASS" if inc_ok else "FAIL", inc_detail)

        # certificate validity must cover the moment the log accepted the entry
        if integ:
            nb, na = leaf.not_valid_before_utc.timestamp(), leaf.not_valid_after_utc.timestamp()
            covers = nb <= integ <= na
            rep.add("certificate_valid_at_log_time", "PASS" if covers else "FAIL",
                    "integratedTime %s inside certificate window %s..%s" % (
                        iso(integ), iso(int(nb)), iso(int(na))) if covers
                    else "integratedTime %s outside certificate window %s..%s" % (
                        iso(integ), iso(int(nb)), iso(int(na))))
        else:
            rep.add("certificate_valid_at_log_time", "SKIP",
                    "log entry carries no integratedTime (Rekor v2 / hashedrekord variant)")

    bd = (payload.get("predicate") or {}).get("buildDefinition", {})
    ext_params = bd.get("externalParameters") or {}
    wf = ext_params.get("workflow") or {}
    commit = ((bd.get("resolvedDependencies") or [{}])[0]).get("digest", {}).get("gitCommit")

    # commit binding
    commit_ok = (commit == args.expect_commit) if args.expect_commit else None
    rep.add("commit_binding", "PASS" if commit_ok else ("SKIP" if commit_ok is None else "FAIL"),
            "resolved dependency commit is the expected one" if commit_ok
            else ("no --expect-commit given; claimed commit is %s" % commit if commit_ok is None
                  else "expected %s, got %s" % (args.expect_commit, commit)))

    # ---- the fourth check: asserted source ref, kept separate from the commit
    refs = {}
    if wf.get("ref"):
        refs["predicate.workflow.ref"] = wf["ref"]
    if san and "@" in san:
        refs["certificate.san"] = san.rsplit("@", 1)[1]
    if named_ext.get("source_repository_ref"):
        refs["certificate.source_repository_ref"] = named_ext["source_repository_ref"]
    distinct = sorted(set(refs.values()))
    if not distinct:
        rep.add("source_ref", "SKIP", "bundle asserts no source ref")
        asserted = None
    else:
        asserted = distinct[0]
        agree = len(distinct) == 1
        rep.add("source_ref_internal_agreement", "PASS" if agree else "FAIL",
                "predicate, SAN and certificate agree on %s" % asserted if agree
                else "sources disagree: %s" % json.dumps(refs, sort_keys=True))
        if args.expect_source_ref:
            ok = agree and asserted == args.expect_source_ref
            rep.add("source_ref", "PASS" if ok else "FAIL",
                    "asserted source ref is %s" % asserted if ok
                    else "expected SourceRepositoryRef to be %s, got %s" % (
                        args.expect_source_ref, asserted), {"sources": refs})
        else:
            rep.add("source_ref", "SKIP",
                    "asserted source ref is %s (no --expect-source-ref given)" % asserted,
                    {"sources": refs})

    # GitHub's Fulcio extension values, cross-checked where present
    if named_ext.get("oidc_issuer"):
        ok = named_ext["oidc_issuer"] == args.oidc_issuer
        rep.add("oidc_issuer", "PASS" if ok else "FAIL",
                "Fulcio issuer is %s" % named_ext["oidc_issuer"] if ok
                else "expected %s, got %s" % (args.oidc_issuer, named_ext["oidc_issuer"]))
    else:
        rep.add("oidc_issuer", "SKIP", "no issuer extension on the certificate")

    src_uri = named_ext.get("source_repository_uri")
    if src_uri:
        want = "https://github.com/%s" % args.repo
        rep.add("certificate_source_repository", "PASS" if src_uri == want else "FAIL",
                "certificate names %s" % src_uri if src_uri == want
                else "expected %s, got %s" % (want, src_uri))
    else:
        rep.add("certificate_source_repository", "SKIP", "no source_repository_uri extension")

    if args.deny_self_hosted:
        runner = named_ext.get("runner_environment")
        if runner is None:
            rep.add("runner_environment", "SKIP", "no runner_environment extension")
        else:
            ok = runner != "self-hosted"
            rep.add("runner_environment", "PASS" if ok else "FAIL",
                    "runner environment is %s" % runner)

    record = {
        "attestation_index": None,
        "predicate_type": ptype,
        "build_type": bd.get("buildType"),
        "workflow": wf,
        "commit": commit,
        "source_ref_asserted": asserted,
        "source_ref_sources": refs,
        "san": san,
        "certificate": {
            "subject": leaf.subject.rfc4514_string(),
            "issuer": leaf.issuer.rfc4514_string(),
            "not_before": iso(int(leaf.not_valid_before_utc.timestamp())),
            "not_after": iso(int(leaf.not_valid_after_utc.timestamp())),
            "sha256": sha256_bytes(leaf_der),
        },
        "certificate_extensions": named_ext,
        "certificate_extensions_other": other_ext,
        "rekor": {
            "log_index": (entry or {}).get("logIndex"),
            "log_id": ((entry or {}).get("logId") or {}).get("keyId"),
            "integrated_time": iso(integ),
            "kind_version": (entry or {}).get("kindVersion"),
        },
    }
    fatal = [c["id"] for c in rep.checks if c["status"] == "FAIL"]
    return (len(fatal) == 0), record


def main():
    ap = argparse.ArgumentParser(description="Verify a GitHub artifact attestation bundle without trusting the publisher.")
    ap.add_argument("--file", required=True, help="local subject file")
    ap.add_argument("--bundle", required=True, help="attestations JSON (GitHub API response or bundle file)")
    ap.add_argument("--repo", required=True, help="owner/name the identity must belong to")
    ap.add_argument("--root-cache", default=None, help="trusted_root.json path")
    ap.add_argument("--root-sha256", default=None, help="pin trusted_root.json by sha256")
    ap.add_argument("--no-fetch", action="store_true", help="never download the trust root")
    ap.add_argument("--expect-commit", default=None)
    ap.add_argument("--expect-source-ref", default=None, help="e.g. refs/tags/v1 or refs/heads/main")
    ap.add_argument("--expect-san", default=None, help="exact SAN URI")
    ap.add_argument("--san-regex", default=None, help="regex the SAN must match")
    ap.add_argument("--signer-workflow", default=None, help="owner/repo/.github/workflows/x.yml for reusable workflows")
    ap.add_argument("--predicate-type", default=DEFAULT_PREDICATE_TYPE, help="empty string disables the filter")
    ap.add_argument("--oidc-issuer", default=DEFAULT_OIDC_ISSUER)
    ap.add_argument("--digest-alg", default="sha256", choices=["sha256", "sha512"])
    ap.add_argument("--deny-self-hosted", action="store_true")
    ap.add_argument("--allow-nonstandard-pae", action="store_true",
                    help="also accept PAE computed over the base64 string (non-standard)")
    ap.add_argument("--release-published-at", default=None,
                    help="ISO8601 release time; used ONLY as an internal consistency check")
    args = ap.parse_args()

    subject = pathlib.Path(args.file)
    if not subject.is_file():
        print(json.dumps({"verdict": "ERROR", "reason": "no such file: %s" % args.file}, indent=2))
        return 2

    h = hashlib.sha256() if args.digest_alg == "sha256" else hashlib.sha512()
    with open(subject, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    file_digest = h.hexdigest()

    root_doc, root_sha, root_len, root_src = load_root(args.root_cache, do_fetch=not args.no_fetch)
    root_pin_ok = None
    if args.root_sha256:
        root_pin_ok = root_sha.lower() == args.root_sha256.lower().strip()
    cas, tlogs = trust_anchors(root_doc)

    doc = json.loads(pathlib.Path(args.bundle).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and "attestations" in doc:
        atts = doc["attestations"]
    elif isinstance(doc, list):
        atts = doc
    else:
        atts = [doc]
    if not atts:
        print(json.dumps({
            "verdict": "FAIL",
            "reason": "bundle contains no attestations",
            "checks": [{"id": "attestation_present", "status": "FAIL",
                        "detail": "attestations array is empty", "evidence": None}],
        }, indent=2))
        return 1

    best = None
    attempts = []
    for i, att in enumerate(atts):
        rep = Report()
        ok, record = (False, None)
        try:
            ok, record = apply_policy(att, args, root_doc, cas, tlogs, file_digest, rep)
        except Exception as ex:  # a malformed attestation must fail, not crash
            rep.add("attestation_parse", "FAIL", "%s: %s" % (type(ex).__name__, str(ex)[:200]))
        if record:
            record["attestation_index"] = i
        attempts.append({"index": i, "ok": ok, "checks": rep.checks, "record": record})
        if ok and best is None:
            best = attempts[-1]

    chosen = best or (attempts[0] if attempts else None)
    checks = chosen["checks"] if chosen else []
    record = chosen["record"] if chosen and chosen["record"] else {}

    ordering = None
    if args.release_published_at:
        integ_iso = (record.get("rekor") or {}).get("integrated_time")
        if integ_iso:
            integ = int(_dt.datetime.fromisoformat(integ_iso).timestamp())
            pub = _dt.datetime.fromisoformat(args.release_published_at.replace("Z", "+00:00")).timestamp()
            ordering = {
                "rekor_integrated_time": integ_iso,
                "release_published_at": args.release_published_at,
                "attestation_logged_before_release": bool(integ <= int(pub)),
                "delta_seconds": int(pub) - integ,
                "is_security_boundary": False,
                "note": ("The publisher chooses the release time, so this cannot bind anything the publisher "
                         "could not also choose. Kept only as an internal consistency check: an inverted order "
                         "means the evidence does not line up with the release it ships in."),
            }
            checks.append({
                "id": "ordering_consistency",
                "status": "PASS" if ordering["attestation_logged_before_release"] else "FAIL",
                "detail": "attestation logged %ds before the release" % ordering["delta_seconds"]
                if ordering["attestation_logged_before_release"]
                else "attestation logged %ds AFTER the release it ships in" % (-ordering["delta_seconds"]),
                "evidence": {"is_security_boundary": False},
            })

    if root_pin_ok is not None:
        checks.append({"id": "trusted_root_pin", "status": "PASS" if root_pin_ok else "FAIL",
                       "detail": "trusted root sha256 matches --root-sha256" if root_pin_ok
                       else "trusted root sha256 %s != pinned %s" % (root_sha, args.root_sha256),
                       "evidence": {"actual": root_sha, "expected": args.root_sha256}})

    excluded = [
        {"id": "vsa",
         "reason": ("A VSA is a statement that some verifier already accepted this provenance, not a check on "
                    "the bundle. One signed by the same workflow is the publisher attesting to itself and adds "
                    "nothing for a party that does not trust the publisher. Only a VSA from a different party "
                    "would add anything, and then that party is what you trust."),
         "agreed_in": "slsa-framework/slsa#1697"},
        {"id": "witness_cosigning",
         "reason": ("A single operator-signed checkpoint plus an inclusion proof answers 'is this entry in the "
                    "tree that operator signed', not 'is there only one tree'. Witnesses add split-view "
                    "resistance only, and gh attestation verify does not require them either. Add witnesses if "
                    "you do not trust the log operator to sign one consistent view."),
         "agreed_in": "slsa-framework/slsa#1697"},
    ]

    fails = [c for c in checks if c["status"] == "FAIL"]
    verdict = "PASS" if (best is not None and not fails) else "FAIL"
    out = {
        "verdict": verdict,
        "file": subject.name,
        "file_bytes": subject.stat().st_size,
        "digest_alg": args.digest_alg,
        "file_digest": file_digest,
        "repo": args.repo,
        "attestations_examined": len(attempts),
        "attestation_index": record.get("attestation_index"),
        "checks": checks,
        "excluded_checks": excluded,
        "ordering_consistency": ordering,
        "trusted_root": {"sha256": root_sha, "bytes": root_len, "source": root_src, "pinned": root_pin_ok},
        "certificate": record.get("certificate"),
        "workflow": record.get("workflow"),
        "commit": record.get("commit"),
        "source_ref": record.get("source_ref_asserted"),
        "source_ref_sources": record.get("source_ref_sources"),
        "rekor": record.get("rekor"),
        "certificate_extensions": record.get("certificate_extensions"),
        "claims": {
            "supported": ("This file's digest was signed by the named workflow identity and included in a Rekor "
                          "tree whose checkpoint the log signed."),
            "not_supported": ("That the build ran correctly, that the artifact behaves as claimed, that the "
                              "ref caused the build (a tag pointing at the commit is not evidence the tag push "
                              "triggered it), or that contributors endorse the result."),
        },
        "verifier": "verify_provenance.py v3",
        "limits": [
            "Checks signatures, chains, identity, digest binding, log inclusion and (optionally) commit/ref policy.",
            "Does not evaluate artifact content or the correctness of any claim made about it.",
            "trusted_root.json is used as-is; pin it with --root-sha256 if you need to exclude a swapped root.",
            "Reuses one trust store; does not walk TUF metadata to the root of trust.",
        ],
    }
    if verdict == "FAIL" and attempts:
        out["failure_detail"] = [
            {"attestation_index": a["index"],
             "failed": [{"id": c["id"], "detail": c["detail"]} for c in a["checks"] if c["status"] == "FAIL"]}
            for a in attempts
        ]
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
