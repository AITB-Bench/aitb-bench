#!/usr/bin/env python3
"""selftest_negative.py - negative controls for verify_provenance.py.

A check that cannot be made to fail is not a check. Each case here mutates one
thing, runs the verifier, and asserts BOTH the exit code and WHICH check turned
red. The regression test for slsa-framework/slsa#1697 is N3: a tag that points at
the same commit must still fail an expected-source-ref of that tag, because the
bundle asserts refs/heads/main.

Run: python selftest_negative.py
Exit: 0 if every case behaved, 1 otherwise.
"""
import base64
import copy
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
VERIFIER = HERE / "verify_provenance.py"
VECTORS = HERE / "vectors"
BUNDLE = VECTORS / "evaluation-protocol.attestations.json"
SUBJECT = VECTORS / "subject.zip"
ROOT = VECTORS / "trusted_root.json"
COMMIT = "a017be1c4b0a20a9aba76723262c84500b0910ec"
PREDICATE = "https://slsa.dev/provenance/v1"
RELEASE = "2026-11-27T13:44:35Z"


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def flip_b64(s: str) -> str:
    """Corrupt one byte of a base64 payload while keeping it valid base64."""
    raw = bytearray(base64.b64decode(s))
    if not raw:
        return s
    raw[len(raw) // 2] ^= 0x01
    return b64e(bytes(raw))


def base_bundle():
    return json.loads(BUNDLE.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ mutations
def m_none(doc):
    return doc


def m_subject_bytes(doc):
    return doc


def m_dsse_sig(doc):
    d = copy.deepcopy(doc)
    sigs = d["attestations"][0]["bundle"]["dsseEnvelope"]["signatures"]
    sigs[0]["sig"] = flip_b64(sigs[0]["sig"])
    return d


def m_inclusion_hash(doc):
    d = copy.deepcopy(doc)
    pm = d["attestations"][0]["bundle"]["verificationMaterial"]["tlogEntries"][0]["inclusionProof"]
    pm["hashes"][1] = flip_b64(pm["hashes"][1])
    return d


def m_checkpoint_sig(doc):
    d = copy.deepcopy(doc)
    cp = d["attestations"][0]["bundle"]["verificationMaterial"]["tlogEntries"][0]["inclusionProof"]["checkpoint"]
    lines = cp["envelope"].rstrip("\n").split("\n")
    tok = lines[-1].split(" ")[-1]
    lines[-1] = lines[-1].replace(tok, flip_b64(tok))
    cp["envelope"] = "\n".join(lines) + "\n"
    return d


def m_integrated_time(doc):
    """Move the log time after the release publication to invert the ordering."""
    import datetime as _dt
    d = copy.deepcopy(doc)
    e = d["attestations"][0]["bundle"]["verificationMaterial"]["tlogEntries"][0]
    release = _dt.datetime.fromisoformat(RELEASE.replace("Z", "+00:00")).timestamp()
    # One hour after the release: definitely inverted. This also leaves the
    # certificate validity window, which is exactly why the ordering check alone
    # cannot be forged - both must be expected to fire.
    e["integratedTime"] = str(int(release) + 3600)
    return d


def m_empty(doc):
    return {"attestations": []}


def m_subject_digest(doc):
    d = copy.deepcopy(doc)
    env = d["attestations"][0]["bundle"]["dsseEnvelope"]
    payload = json.loads(base64.b64decode(env["payload"]))
    payload["subject"][0]["digest"]["sha256"] = "0" * 64
    env["payload"] = b64e(json.dumps(payload, separators=(",", ":")).encode())
    return d


# ----------------------------------------------------------------------- cases
# name, bundle mutation, extra argv, expected failed-check ids, expected exit
CASES = []
CASES.append(("P0 baseline (no mutation)", m_none, [], [], 0))
CASES.append(("N1 corrupted subject file", "TAMPER_FILE", [], ["subject_digest"], 1))
CASES.append(("N2 wrong --expect-commit", m_none, ["--expect-commit", "deadbeef" * 5], ["commit_binding"], 1))
CASES.append(("N3 tag ref (the #1697 case)", m_none,
              ["--expect-source-ref", "refs/tags/evidence-20261127b"], ["source_ref"], 1))
CASES.append(("N4 wrong --root-sha256", m_none, ["--root-sha256", "00" * 32], ["trusted_root_pin"], 1))
CASES.append(("N5 cross-repo identity", m_none,
              ["--repo", "AITB-Bench/aitb-bench"],
              ["certificate_identity", "certificate_source_repository"], 1))
CASES.append(("N6 tampered DSSE signature", m_dsse_sig, [], ["dsse_signature"], 1))
CASES.append(("N7 tampered inclusion hash", m_inclusion_hash, [], ["merkle_inclusion"], 1))
CASES.append(("N8 tampered checkpoint signature", m_checkpoint_sig, [], ["checkpoint_signature"], 1))
CASES.append(("N9 inverted release time", m_integrated_time, [],
              ["ordering_consistency", "certificate_valid_at_log_time"], 1))
CASES.append(("N10 wrong --predicate-type", m_none,
              ["--predicate-type", "https://example.com/not-slsa"], ["predicate_type"], 1))
CASES.append(("N11 bundle asserts wrong subject digest", m_subject_digest, [], ["subject_digest"], 1))
CASES.append(("N12 empty attestations (must not crash)", m_empty, [], ["attestation_present"], 1))


def run(args):
    env = ["--file", str(SUBJECT), "--repo", "LGD-Eval/evaluation-protocol",
           "--bundle", str(TMP / "b.json"), "--root-cache", str(ROOT),
           "--root-sha256", ROOT_SHA, "--release-published-at", "2026-11-27T13:44:35Z"]
    p = subprocess.run([sys.executable, str(VERIFIER)] + env + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return p.returncode, json.loads(p.stdout)
    except Exception:
        return p.returncode, {"verdict": "UNPARSEABLE", "stdout": p.stdout[:400], "stderr": p.stderr[:400]}


def main():
    global TMP, ROOT_SHA
    import hashlib
    ROOT_SHA = hashlib.sha256(ROOT.read_bytes()).hexdigest()
    bad = 0
    rows = []
    with tempfile.TemporaryDirectory() as td:
        TMP = pathlib.Path(td)
        for name, mut, extra, want_fail, want_exit in CASES:
            if mut == "TAMPER_FILE":
                data = SUBJECT.read_bytes()
                (TMP / "tampered.zip").write_bytes(data + b"\x00")
                args = ["--file", str(TMP / "tampered.zip")] + extra
                env_extra = []
                code, out = run(args)
            else:
                doc = mut(base_bundle())
                (TMP / "b.json").write_text(json.dumps(doc), encoding="utf-8")
                code, out = run(extra)
            fails = sorted({c["id"] for c in out.get("checks", []) if c.get("status") == "FAIL"})
            if "failure_detail" in out:
                for a in out["failure_detail"]:
                    for f in a["failed"]:
                        if f["id"] not in fails:
                            fails.append(f["id"])
            missing = [f for f in want_fail if f not in fails]
            ok = (code == want_exit) and not missing
            if not ok:
                bad += 1
            rows.append((ok, name, code, want_exit, fails, missing, out.get("verdict")))

    print("%-38s %-6s %-6s %-9s %s" % ("case", "exit", "want", "verdict", "failed checks"))
    print("-" * 118)
    for ok, name, code, want_exit, fails, missing, verdict in rows:
        mark = "OK " if ok else "BAD"
        extra = "" if ok else "  <-- missing:%s" % missing
        print("%s %-34s %-6s %-6s %-9s %s%s" % (
            mark, name, code, want_exit, verdict, ",".join(fails) or "-", extra))
    print("-" * 118)
    print("%d cases, %d mismatched" % (len(rows), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
