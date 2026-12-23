# Generated from nakedearth-maps/configs: edit there.
"""The build part: the repo's builds, which wait until nothing cheaper failed."""

import core

PART = "build"


def check(report, paths, custom):
    core.run_part(report, paths, custom, PART)
