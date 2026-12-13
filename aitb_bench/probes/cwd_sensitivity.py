#!/usr/bin/env python3
"""Run one script under two working directories and say whether the reading changed.

Why: a verdict that depends on where the harness happened to stand is not a reading of the thing under
test. This probe takes the script once, runs it twice with different cwds, and compares stdout and the
exit code. It is deliberately not clever: same script, same arguments, two directories.

Usage (from the package directory, so relative paths behave like a preset's `cmd`):

    python probes/cwd_sensitivity.py --script ../examples/instrument/instrument.py --args "--fixture good"

Exit codes:
    0  identical (stdout and rc equal under both cwds)   -> prints "IDENTICAL"
    1  different                                         -> prints "DIFFERENT" and both readings
    2  usage error, or the script could not be run under one of the cwds
"""
import argparse
import os
import shlex
import subprocess
import sys


def run(abs_script, args, cwd):
    try:
        p = subprocess.run([sys.executable, abs_script] + args, cwd=cwd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 125, "[exception] %s" % e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    # A single string, split here: argparse would treat a value like "--fixture" as an option.
    ap.add_argument("--args", default="")
    a = ap.parse_args()
    extra = shlex.split(a.args) if a.args else []

    start = os.getcwd()
    abs_script = os.path.abspath(os.path.join(start, a.script))
    if not os.path.exists(abs_script):
        print("USAGE_ERROR script not found: %s" % abs_script)
        return 2

    other = os.path.dirname(start) or start
    rc1, out1 = run(abs_script, extra, start)
    rc2, out2 = run(abs_script, extra, other)

    if rc1 == 125 or rc2 == 125:
        print("USAGE_ERROR could not run under both cwds")
        return 2

    if rc1 == rc2 and out1 == out2:
        print("IDENTICAL rc=%d under %s and %s" % (rc1, start, other))
        return 0

    print("DIFFERENT")
    print("  cwd A (%s): rc=%d out=%r" % (start, rc1, out1.strip()[:200]))
    print("  cwd B (%s): rc=%d out=%r" % (other, rc2, out2.strip()[:200]))
    return 1


if __name__ == "__main__":
    sys.exit(main())
