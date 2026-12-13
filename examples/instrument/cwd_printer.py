#!/usr/bin/env python3
"""A deliberately cwd-dependent reading: prints the working directory it was started in.

Used by presets/harness-sensitivity.json as the negative control: a probe that compares two cwds MUST
report DIFFERENT for this script. If it ever reports IDENTICAL, the probe is not reading the directory.
"""
import os
import sys

print("cwd=%s" % os.getcwd())
sys.exit(0)
