"""make_broken_control_preset.py — 造一个"负控失效"的 preset，用来证明台子还抓得住。

把 selftest 的某条负控改成检查一个确实存在的文件（`../README.md`，相对 `aitb_bench/`），
这条检查于是必然 PASS —— 而它被要求必须 FAIL。台子应当据此刻出 `negctl_violations=1` 并以非零退出。

用法：
    python tools/make_broken_control_preset.py <输出目录>
    AITB_PRESETS=<输出目录> aitb selftest_broken_control     # 期望 exit 1

这不是玩具：一个只会变红的台子和一个只会变绿的台子一样没用。这条反回归检查的正是
"当负控不再变红时，台子会不会假装没事"。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "aitb_bench", "presets", "selftest.json")


def main(argv):
    out = argv[1] if len(argv) > 1 else "ci_presets"
    doc = json.load(open(SRC, encoding="utf-8"))
    hit = None
    for c in doc["checks"]:
        if c.get("expect_status") == "FAIL":
            hit = c
            break
    if hit is None:
        print("selftest preset 里没有负控，无法造失效样例")
        return 2
    hit.clear()
    hit.update({"id": "self.detects-missing-file", "type": "files",
                "paths": [{"path": "../README.md"}], "expect_status": "FAIL"})
    doc["name"] = "selftest_broken_control"
    doc["title"] = "负控失效样例（应当被判红）"
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "selftest_broken_control.json")
    json.dump(doc, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("written:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))