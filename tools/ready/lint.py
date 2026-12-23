# Generated from nakedearth-maps/configs: edit there.
"""The lint part: ready's own tests when ready changed, then the repo's lint and format checks."""

import glob
import os
import sys

import core

PART = "lint"
SELF_TESTS = ("test/test_*.py", "custom/test/test_*.py")


def self_tests():
    """Ready's tests, shared and this repo's, as paths from the repo's root."""
    found = []
    for pattern in SELF_TESTS:
        found += sorted(glob.glob(os.path.join(core.HERE, pattern)))
    return [os.path.relpath(path, core.ROOT) for path in found]


def check_self(report, paths):
    """3843 a change to ready is held to ready's tests before it judges anything else."""
    if not any(path.startswith("tools/ready/") for path in paths) or report.done("ready's tests"):
        return
    failed = []
    for test in self_tests():
        log = "ready-" + os.path.basename(os.path.dirname(os.path.dirname(test))) + "-" + os.path.basename(test)
        status, output = core.run([sys.executable, test], log=log.replace(".py", ".log"))
        if status != 0:
            failed += [f"{test}:", *output.splitlines()[-10:]]
    report.judge("ready's tests", failed)


def check(report, paths, custom):
    check_self(report, paths)
    core.run_part(report, paths, custom, PART)
