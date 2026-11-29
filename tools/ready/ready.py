#!/usr/bin/env python3
"""The one command before a pull request is marked ready: every local check, in order.

Everything in tools/ready/ but custom/ is the same in all nine repos (CLAUDE.md, shared rules).
It checks the branch, its commits and the pull request's words, then the repo's own checks from
custom/checks.py for what the branch changed, part by part: lint, build, unit. Docs alone run
nothing. A check this machine cannot run is left, by name, for one that can.

    tools/ready/ready.py                    # every part; exit 0: mark it ready, 1: fix, push, run again
    tools/ready/ready.py --mark             # the same, then `gh pr ready` and the label `full`
    tools/ready/ready.py --basic --mark     # all but what needs a simulator, and the label `basic`
    tools/ready/ready.py --lint --unit      # only those parts: never Ready, a quicker look
    tools/ready/ready.py --list             # which checks the branch's changes would run
    tools/ready/ready.py --request pr.json  # without gh: the pull request as `gh pr view --json` gives it

Exit 2: everything this machine can run passed, and what is left is named. Logs are in
.build/ready/.
"""

import argparse
import shutil
import sys

# Run as a script, this folder is first on Python's path, so the parts beside it import.
import branch
import build
import core
import lint
import unit

PARTS = {"lint": lint, "build": build, "unit": unit}


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--branch", action="store_true", help="only the branch, its commits and the PR's words")
    for part in core.PARTS:
        parser.add_argument(f"--{part}", action="store_true", help=f"the {part} part of the repo's checks")
    parser.add_argument("--list", action="store_true", help="name the checks the branch's changes would run")
    parser.add_argument("--basic", action="store_true", help="every part but the checks that need a simulator")
    parser.add_argument("--mark", action="store_true", help="mark the pull request ready when all passed")
    parser.add_argument("--request", help=f"the pull request as `gh pr view --json {branch.REQUEST_FIELDS}` gives it")
    args = parser.parse_args(argv)
    chosen = [part for part in core.PARTS if getattr(args, part)]
    args.whole = not args.branch and not chosen
    args.parts = list(core.PARTS) if args.whole else chosen
    if args.mark and not args.whole:
        parser.error("--mark needs every part: run it without --branch, --lint, --build or --unit")
    if args.basic and not args.whole:
        parser.error("--basic is every part but the simulator's: run it without --branch, --lint, --build or --unit")
    return args


def listing(paths, custom):
    """Each part's checks and the changed paths that reach them."""
    lines = []
    for part in core.PARTS:
        own = ["ready's tests"] if part == "lint" and any(path.startswith("tools/ready/") for path in paths) else []
        named = getattr(custom, "NAMES", {}).get(part)
        if named:
            lines.append(f"{part}: {', '.join(own + named)}")
            continue
        checks = [check for check in getattr(custom, "CHECKS", []) if check.part == part]
        reached = own + [check.name for check in checks if core.covered(check, paths)]
        lines.append(f"{part}: {', '.join(reached) or 'nothing these changes reach'}")
    return lines


def main(argv=None):
    args = parse(argv)
    core.BASIC = args.basic
    report = core.Report()
    base = branch.default_branch()
    changed = branch.changed_paths(base)
    paths = core.code_paths(changed)
    custom = core.load_custom()
    if args.list:
        print("\n".join(listing(paths, custom)))
        return 0

    request = branch.check(report, base, args.request) if args.whole or args.branch else None
    if args.parts and not changed:
        report.fail("changes", ["the branch changes nothing yet"])
    elif args.parts and not paths:
        report.passed("docs alone", "no checks to run")
    else:
        for part in args.parts:
            PARTS[part].check(report, paths, custom)

    status = core.verdict(report) if args.whole else part_verdict(report, args)
    label = "basic" if args.basic else "full"
    if status == 0 and args.mark and request:
        return mark(request, label)
    if status == 0 and args.whole and not args.mark:
        print(f"Mark it: {core.COMMAND}{' --basic' * args.basic} --mark, which labels it `{label}`")
    return status


def mark(request, label):
    """A draft marked ready, then labelled with the run that passed: `basic` or `full`."""
    number = str(request["number"])
    if not shutil.which("gh"):
        print(f"Mark #{number} ready and label it `{label}` by hand: no gh here.")
        return 0
    if request.get("isDraft", request.get("draft")):
        status = core.run(["gh", "pr", "ready", number])[0]
        if status != 0:
            return status
    labelled = ["gh", "pr", "edit", number, "--add-label", label]
    if core.run(labelled)[0] == 0:
        return 0
    # 3889 gh adds only a label the repo has, so a repo's first one is made
    core.run(["gh", "label", "create", label])
    return core.run(labelled)[0]


def part_verdict(report, args):
    """Some parts alone: their faults, never Ready, since the rest did not run."""
    shown = ", ".join(["branch"] * args.branch + args.parts)
    if report.failed:
        print(f"\n{shown}: failed after {report.total()}: {', '.join(report.failed)}.")
        return 1
    left = f"; left for another machine: {', '.join(report.left)}" if report.left else ""
    print(f"\n{shown}: passed, in {report.total()}{left}. Ready needs every part: run {core.COMMAND}.")
    return 2 if report.left else 0


if __name__ == "__main__":
    sys.exit(main())
