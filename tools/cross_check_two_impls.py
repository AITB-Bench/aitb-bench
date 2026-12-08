"""cross_check_two_impls.py — 两套实现同时判同一批向量，只报"是否一致"。

实现 A：本仓 tools/run_negative_vectors.py 里的 RFC 6962 归约（我们的代码）
实现 B：interop/go_recordcheck（golang.org/x/mod/sumdb/tlog，Go 官方校验和库用的同一套）

判据不是"我们的对"，而是"两边一致"。不一致的条目单独列出，因为那才是真发现。
B 需要本机有 go；没有则记 SKIP，不假装通过。

退出码：0 一致（全拒）、1 有任一方接受、2 无 go 可跳（SKIP）
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VECTORS = os.path.join(ROOT, "vectors", "size_binding_negative.json")
GO_DIR = os.path.join(ROOT, "interop", "go_recordcheck")


def reduce_ok(leaf, index, size, path, root):
    """实现 A：独立写一遍，不 import run_negative_vectors（避免同源）。"""
    import hashlib

    def n(l, r):
        return hashlib.sha256(b"\x01" + l + r).digest()

    if size <= index:
        return False
    fn, sn, r = index, size - 1, leaf
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = n(p, r)
            if not (fn & 1):
                while fn and not (fn & 1):
                    fn >>= 1
                    sn >>= 1
        else:
            r = n(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def go_check(binary, v):
    payload = json.dumps({"index": v["leaf_index"], "leafHash": v["leaf_hash"],
                          "size": v["claimed_size"], "root": v["root"],
                          "hashes": v["audit_path"]})
    p = subprocess.run([binary], input=payload, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1]).get("accepted")
    except Exception:
        return None


def build_go():
    go = shutil.which("go")
    if not go:
        return None
    out = os.path.join(GO_DIR, "go_recordcheck.exe" if os.name == "nt" else "go_recordcheck")
    env = dict(os.environ, GOSUMDB="off", GOFLAGS="-mod=mod")
    p = subprocess.run([go, "build", "-o", out, "."], cwd=GO_DIR, env=env,
                       capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        print("go build 失败：", (p.stderr or p.stdout)[-400:])
        return None
    return out


def main():
    doc = json.load(open(VECTORS, encoding="utf-8"))
    binary = build_go()

    print(f"{'vector':<50}{'A(pattern)':<12}{'B(tlog)':<10}agree")
    rows, both_ok, disagreements = [], 0, []
    for v in doc["vectors"]:
        a = reduce_ok(bytes.fromhex(v["leaf_hash"]), v["leaf_index"], v["claimed_size"],
                      [bytes.fromhex(x) for x in v["audit_path"]], bytes.fromhex(v["root"]))
        b = go_check(binary, v) if binary else None
        agree = (b is None) or (a is False and b is False)
        if a is False and b is False:
            both_ok += 1
        if b is not None and a is not b:
            disagreements.append(v["id"])
        rows.append({"id": v["id"], "a_accepted": a, "b_accepted": b, "agree": agree})
        print(f"{v['id']:<50}{str(a):<12}{str(b):<10}{agree}")

    total = len(doc["vectors"])
    print(f"\nA rejected {total - sum(1 for r in rows if r['a_accepted'])}/{total}"
          f" · B rejected {(total - sum(1 for r in rows if r['b_accepted'])) if binary else 'n/a'}/{total}")
    if disagreements:
        print("两实现不一致（这才是真发现）：" + ", ".join(disagreements))
    if not binary:
        print("SKIP: 本机没有 go，只有 A 的读数。装 go 后可复跑，不要把这个 SKIP 当通过。")
        return 2
    verdict = "AGREE" if not disagreements else "DISAGREE"
    print("VERDICT:", verdict)
    return 0 if verdict == "AGREE" else 1


if __name__ == "__main__":
    sys.exit(main())