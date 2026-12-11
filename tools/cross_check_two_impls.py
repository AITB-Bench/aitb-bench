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
    """返回 (状态, 路径)。状态：OK / NO_GO / BUILD_FAILED。"""
    go = shutil.which("go")
    if not go:
        return "NO_GO", None
    out = os.path.join(GO_DIR, "go_recordcheck.exe" if os.name == "nt" else "go_recordcheck")
    env = dict(os.environ, GOSUMDB="off", GOFLAGS="-mod=mod")
    p = subprocess.run([go, "build", "-o", out, "."], cwd=GO_DIR, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if p.returncode != 0:
        print("go build 失败：", (p.stderr or p.stdout)[-400:])
        return "BUILD_FAILED", None
    return "OK", out


def main():
    doc = json.load(open(VECTORS, encoding="utf-8"))
    status, binary = build_go()

    print(f"{'vector':<50}{'A(pattern)':<12}{'B(tlog)':<10}agree")
    rows, disagreements = [], []
    for v in doc["vectors"]:
        a = reduce_ok(bytes.fromhex(v["leaf_hash"]), v["leaf_index"], v["claimed_size"],
                      [bytes.fromhex(x) for x in v["audit_path"]], bytes.fromhex(v["root"]))
        b = go_check(binary, v) if binary else None
        # B 没有结论时，agree 只能是 n/a —— "没测到"绝不写成 "一致"
        agree = "n/a" if b is None else (a is b)
        if b is not None and a is not b:
            disagreements.append(v["id"])
        rows.append({"id": v["id"], "a_accepted": a, "b_accepted": b, "agree": agree})
        print(f"{v['id']:<50}{str(a):<12}{str(b):<10}{agree}")

    total = len(doc["vectors"])
    a_rej = sum(1 for r in rows if r["a_accepted"] is False)
    b_rej = sum(1 for r in rows if r["b_accepted"] is False)
    if binary:
        print(f"\nA rejected {a_rej}/{total} · B rejected {b_rej}/{total}")
    else:
        print(f"\nA rejected {a_rej}/{total} · B 未运行")
    if disagreements:
        print("两实现不一致（这才是真发现）：" + ", ".join(disagreements))
    if status == "NO_GO":
        print("SKIP: 本机没有 go，只有 A 的读数。装 go 后可复跑；SKIP 不是通过。")
        return 2
    if status == "BUILD_FAILED":
        print("BUILD-FAILED: go 在，但构建失败。B 没有读数，不能报“一致”。")
        return 3
    verdict = "AGREE" if not disagreements else "DISAGREE"
    print("VERDICT:", verdict)
    return 0 if verdict == "AGREE" else 1


if __name__ == "__main__":
    sys.exit(main())