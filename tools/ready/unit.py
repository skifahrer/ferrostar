# Generated from nakedearth-maps/configs: edit there.
"""The unit part: the repo's unit tests, for what the branch changed."""

import core

PART = "unit"


def check(report, paths, custom):
    core.run_part(report, paths, custom, PART)
