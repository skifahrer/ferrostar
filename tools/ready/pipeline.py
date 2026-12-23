# Generated from nakedearth-maps/configs: edit there.
"""A workflow/ or action/ branch: its pipeline's validation in place of the repo's own checks."""

import os

import core

KINDS = ("workflow", "action")
WORKFLOWS = (".github/workflows/*.yml", ".github/workflows/*.yaml")
ACTIONS = ("*action.yml", "*action.yaml")
SCRIPTS = (".github/scripts/*",)
CHECKS = [
    core.Check("workflows", ["actionlint"], covers=WORKFLOWS, tool="actionlint-py==1.7.12.24", on_paths=True),
    core.Check(
        "actions",
        ["check-jsonschema", "--builtin-schema", "vendor.github-actions"],
        covers=ACTIONS,
        tool="check-jsonschema==0.33.0",
        on_paths=True,
    ),
    core.Check(
        "workflow scripts' tests",
        ["python3", "-m", "unittest", "discover", "-s", ".github/scripts", "-p", "test_*.py"],
        covers=SCRIPTS,
    ),
]


def is_pipeline(branch):
    """Whether the branch's kind is one of KINDS."""
    return branch.partition("/")[0] in KINDS


def outside(paths):
    """The changed paths a pipeline branch may not hold: all but .github/ and actions."""
    return [
        path
        for path in paths
        if not (path.startswith(".github/") or "/.github/" in path)
        and os.path.basename(path) not in ("action.yml", "action.yaml")
    ]


def check(report, paths):
    """4013 what a pipeline change needs, all on Linux, so a cloud session can say Ready."""
    stray = outside(paths)
    report.judge(
        "pipeline only",
        [f"`{path}` is no workflow or action: book that work on a branch of another kind" for path in stray],
    )
    core.run_checks(report, paths, CHECKS)
    if not any(core.covered(each, paths) for each in CHECKS):
        report.passed("pipeline", "no workflow, action or workflow script changed")
