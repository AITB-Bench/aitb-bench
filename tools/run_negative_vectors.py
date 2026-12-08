"""run_negative_vectors.py — 一套可被判否的负向量，任何人可跑。

背景：RFC 9942 的 inclusion receipt 只签叶与根，声明尺寸（tree size）不在签名覆盖内。
于是同一份回执在不同声明尺寸下可能仍然通过校验——尺寸是"声明"，不是"承诺"。

本脚本把 10 条"尺寸被改过"的向量喂给一个 RFC 6962 包含归约器：
  归约结果 == 给定根  →  接受（说明实现把尺寸当成了可信输入）→ 记 FAIL
  否则                →  拒绝（符合预期）                        → 记 PASS

用法：
  python tools/run_negative_vectors.py            # 默认读 vectors/size_binding_negative.json
  python tools/run_negative_vectors.py <文件>      # 或指定路径

退出码：0 双向通过（PASS）／1 有错判（FAIL）／2 输入不可读／3 只跑了单向（PARTIAL）

双向：同目录下若有 size_binding_positive.json，则同时跑"应过"一侧。只跑应拒一侧抓不住
"把什么都拒掉"的实现（draft-zhang-audit-record-limits-00 §6 要求每条要求都有应拒与应过的一对）。

注意（适用范围）：
  本判据只回答"这个归约器认不认这个尺寸"。它不判断该尺寸是否被上游日志承诺过，
  也不判断回执签名有效。向量集 10 条全部来自真实回执的尺寸改写，不含伪造叶子。
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CANDIDATES = [
    os.path.join(HERE, "vectors", "size_binding_negative.json"),
    os.path.join(os.path.dirname(HERE), "vectors", "size_binding_negative.json"),
]


def node(l, r):
    return hashlib.sha256(b"\x01" + l + r).digest()


def reduce_proof(leaf, index, size, path):
    """RFC 9162 §2.1.3.2 的包含证明归约。归约不到根则返回 None。"""
    if size <= index:
        return None
    fn, sn, r = index, size - 1, leaf
    for p in path:
        if sn == 0:
            return None
        if fn & 1 or fn == sn:
            r = node(p, r)
            if not (fn & 1):
                while fn and not (fn & 1):
                    fn >>= 1
                    sn >>= 1
        else:
            r = node(r, p)
        fn >>= 1
        sn >>= 1
    return r if sn == 0 else None


def find_vectors(argv):
    if len(argv) > 1:
        return argv[1]
    for c in CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def positive_path(vf):
    """同目录下的应过一侧。缺了不报错，但要明说"只跑了单向"，不算通过。"""
    cand = os.path.join(os.path.dirname(vf), "size_binding_positive.json")
    return cand if os.path.exists(cand) else None


def main():
    vf = find_vectors(sys.argv)
    if not vf or not os.path.exists(vf):
        print("no vector file found (tried: " + "; ".join(CANDIDATES) + ")")
        return 2
    doc = json.load(open(vf, encoding="utf-8"))
    vs = doc["vectors"]
    accepted_ids = []
    for v in vs:
        got = reduce_proof(bytes.fromhex(v["leaf_hash"]), v["leaf_index"],
                           v["claimed_size"], [bytes.fromhex(x) for x in v["audit_path"]])
        bad = got is not None and got.hex() == v["root"]
        print(f"{v['id']:<52} claimed={v['claimed_size']:>13,} "
              f"{'ACCEPTED(bad)' if bad else 'rejected(ok)'}")
        if bad:
            accepted_ids.append(v["id"])
    print(f"\nrejected {len(vs) - len(accepted_ids)}/{len(vs)}  accepted {len(accepted_ids)}/{len(vs)}")
    if accepted_ids:
        print("ACCEPTED though it should be rejected: " + ", ".join(accepted_ids))

    # 判别对的另一侧：同一批回执在真值下必须被接受。
    # 只拒不收和只收不拒的实现同样是坏的（draft-zhang-audit-record-limits-00 §6）。
    pf = positive_path(vf)
    refused_ids, n_pos = [], 0
    if pf:
        pdoc = json.load(open(pf, encoding="utf-8"))
        print()
        for v in pdoc["vectors"]:
            n_pos += 1
            got = reduce_proof(bytes.fromhex(v["leaf_hash"]), v["leaf_index"],
                               v["claimed_size"], [bytes.fromhex(x) for x in v["audit_path"]])
            ok = got is not None and got.hex() == v["root"]
            print(f"{v['id']:<52} claimed={v['claimed_size']:>13,} "
                  f"{'accepted(ok)' if ok else 'REJECTED(bad)'}")
            if not ok:
                refused_ids.append(v["id"])
        print(f"\npositive side: accepted {n_pos - len(refused_ids)}/{n_pos}")

    print()
    if not pf:
        print("NOTE: no accepting-vector file beside the rejecting one; this run is one-directional "
              "(it catches a verifier that accepts everything, not one that rejects everything).")
    if accepted_ids or refused_ids:
        if accepted_ids:
            print("FAIL: should have been rejected, was accepted ->", ", ".join(accepted_ids))
        if refused_ids:
            print("FAIL: should have been accepted, was rejected ->", ", ".join(refused_ids))
        print("VERDICT: FAIL")
        return 1
    if not pf:
        print("VERDICT: PARTIAL (one-directional; not a pass)")
        return 3
    print("VERDICT: PASS (both directions: rejecting vectors rejected, accepting vectors accepted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())