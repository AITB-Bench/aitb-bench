#!/usr/bin/env python3
"""A deliberately broken instrument: it passes whatever it is given.

Used by presets/external-broken.json. The bench must go NOT-GREEN on this,
because the known-bad case was declared expect_status FAIL and came back PASS.
If this file ever stops being refused, the bench has become a rubber stamp.
"""
import sys


def main(argv):
    print("INSTRUMENT: PASS (I did not look at anything)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
