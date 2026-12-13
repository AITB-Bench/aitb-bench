#!/usr/bin/env python3
"""A stand-in instrument: the smallest thing that can pass and can fail.

This is an example for docs/ATTACH-YOUR-INSTRUMENT.md, not part of the bench.
It emits one marker line and one exit code, which is the whole contract:

    --fixture good  -> prints "INSTRUMENT: PASS"  and exits 0
    --fixture bad   -> prints "INSTRUMENT: FAIL ..." and exits 1

An instrument that printed PASS for both fixtures would be a rubber stamp, and
presets/external-broken.json exists to make sure the bench refuses that.
"""
import sys


def main(argv):
    if "--fixture" not in argv:
        print("usage: instrument.py --fixture good|bad")
        return 2
    i = argv.index("--fixture")
    fixture = argv[i + 1] if i + 1 < len(argv) else ""
    if fixture == "good":
        print("INSTRUMENT: PASS (fixture=good)")
        return 0
    if fixture == "bad":
        print("INSTRUMENT: FAIL (fixture=bad: a known defect was planted and found)")
        return 1
    print("unknown fixture: %r" % fixture)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
