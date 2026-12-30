#!/usr/bin/env python3
# Generated from nakedearth-maps/configs: edit there.
"""The one command before a pull request is marked ready: every local check, in order.

Everything in tools/ready/ but custom/ is the same in all thirteen repos (CLAUDE.md, shared rules).
A merge conflict with the default branch, or under 15 GB free for a full run on a Mac, stops it
first, again before the parts and before a check that asks (`merges_first`, or
`core.still_merges` in a repo's own part, as a Release build). Under 20 GB free such a run warns
the user to free disk; `--basic` minds neither.
Before that a whole run tidies the repository on GitHub (repository.py): `master` is its one
default branch, and the branches of merged pull requests go. What it may not do there only warns.
It checks the branch, its commits and the pull request's words, then the repo's own checks from
custom/checks.py for what the branch changed, part by part: lint, build, unit. Docs alone run
nothing, and a `workflow/` or `action/` branch only its pipeline's validation (pipeline.py). A check
this machine cannot run is left, by name, for one that can.

    tools/ready/ready.py                    # every part; exit 0: mark it ready, 1: fix, push, run again
    tools/ready/ready.py --mark             # the same, then `gh pr ready` and the label `done-full`
    tools/ready/ready.py --basic --mark     # all but what needs a simulator, and `done-basic`
    tools/ready/ready.py --docs --mark      # Markdown alone: the branch part, and `done-full`
    tools/ready/ready.py --resume           # after a broken run: skip the checks it passed, run the rest
    tools/ready/ready.py --lint --unit      # only those parts: never Ready, a quicker look
    tools/ready/ready.py --list             # which checks the branch's changes would run
    tools/ready/ready.py --request pr.json  # without gh: the pull request as `gh pr view --json` gives it
    tools/ready/ready.py --state coding     # the pull request's state label, the one before taken off;
                                            # a working state also takes the marks off and makes it a draft
    tools/ready/ready.py --paint            # every state, mark, place and flag label in its colour
    tools/ready/ready.py --hand-over        # `take me`: left unfinished, its Continuation paragraph says how on
    tools/ready/ready.py --take-over        # `take me` off, and the Continuation paragraph shown
    tools/ready/ready.py --runs             # the ready runs going on, from any tree, each with its step

A run first claims its pull request (its repo and branch) in ~/.ready/runs.json, which every tree
shares, and keeps there its step and when it last moved; it takes the entry off when it ends. One
started while another runs for the same pull request stops at once, exit 3, naming the other.

Exit 2: everything this machine can run passed, and what is left is named. Logs are in
.build/ready/. Each check is numbered; a whole run keeps what passed in .build/ready/progress.json,
and `--resume` skips those checks of the parts, while the branch's and the merges' run again.
A whole run labels the pull request `ready running`, then `ready`, `bug fixing` or
`waiting for mac` (`waiting for ci` on a Mac) by how it ended; `--mark` swaps the state for `done-basic` or `done-full`.
"""

import argparse
import json
import shutil
import signal
import sys

# Run as a script, this folder is first on Python's path, so the parts beside it import.
import branch
import build
import core
import lint
import others
import pipeline
import repository
import runs
import states
import unit

PARTS = {"lint": lint, "build": build, "unit": unit}


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--branch", action="store_true", help="only the branch, its commits and the PR's words")
    for part in core.PARTS:
        parser.add_argument(f"--{part}", action="store_true", help=f"the {part} part of the repo's checks")
    parser.add_argument("--list", action="store_true", help="name the checks the branch's changes would run")
    parser.add_argument("--basic", action="store_true", help="every part but the checks that need a simulator")
    parser.add_argument("--docs", action="store_true", help="a change to Markdown alone: any other file fails")
    parser.add_argument("--mark", action="store_true", help="mark the pull request ready when all passed")
    parser.add_argument("--resume", action="store_true", help="skip the checks the whole run before passed")
    parser.add_argument("--request", help=f"the pull request as `gh pr view --json {branch.REQUEST_FIELDS}` gives it")
    parser.add_argument("--state", choices=states.NAMES, help="label the pull request with this state, and only it")
    parser.add_argument(
        "--pr", type=int, help="with --state, --hand-over or --take-over, the PR's number when not this branch's"
    )
    parser.add_argument("--paint", action="store_true", help="make or recolour every state, mark, place and flag label")
    parser.add_argument("--hand-over", action="store_true", help="label the unfinished pull request `take me`")
    parser.add_argument("--take-over", action="store_true", help="take `take me` off and show the continuation")
    parser.add_argument("--others", action="store_true", help="list the open PRs of the thirteen repos and configs")
    parser.add_argument("--merge-unblocking", type=int, metavar="PR", help="merge a done-full PR the others wait on")
    parser.add_argument("--because", default="", help="with --merge-unblocking, what it unblocks")
    parser.add_argument("--runs", action="store_true", help="list the ready runs going on, from every tree")
    args = parser.parse_args(argv)
    chosen = [part for part in core.PARTS if getattr(args, part)]
    args.whole = not args.branch and not chosen
    args.parts = list(core.PARTS) if args.whole else chosen
    if args.mark and not args.whole:
        parser.error("--mark needs every part: run it without --branch, --lint, --build or --unit")
    if args.basic and not args.whole:
        parser.error("--basic is every part but the simulator's: run it without --branch, --lint, --build or --unit")
    if args.resume and (not args.whole or args.list):
        parser.error("--resume goes on a whole run: run it without --branch, --lint, --build, --unit or --list")
    if args.docs and (args.basic or not args.whole):
        parser.error("--docs is the whole run for docs: run it without --basic, --branch, --lint, --build or --unit")
    labelling = [
        bool(args.state),
        args.paint,
        args.hand_over,
        args.take_over,
        args.others,
        bool(args.merge_unblocking),
        args.runs,
    ]
    checking = args.mark or args.basic or args.docs or args.list or args.resume
    if any(labelling) and (sum(labelling) > 1 or not args.whole or checking):
        parser.error(
            "--state, --paint, --hand-over, --take-over, --others, --merge-unblocking and --runs run alone:"
            " they check nothing"
        )
    if args.because and not args.merge_unblocking:
        parser.error("--because goes with --merge-unblocking")
    args.labelling = any(labelling)
    return args


def listing(paths, custom, branch_name=""):
    """Each part's checks and the changed paths that reach them."""
    if pipeline.is_pipeline(branch_name):
        reached = [check.name for check in pipeline.CHECKS if core.covered(check, paths)]
        return [f"pipeline: {', '.join(reached) or 'nothing these changes reach'}"]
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


def numbered(number):
    """Pull request `number` as the GitHub API gives it, or only its number without gh."""
    status, output = states.gh(f"repos/{{owner}}/{{repo}}/pulls/{number}") if shutil.which("gh") else (1, "")
    return json.loads(output) if status == 0 and output.strip() else {"number": number}


def repo_name():
    """This checkout's `owner/repo`, as gh reads it from the remote."""
    status, output = states.gh("repos/{owner}/{repo}", "--jq", ".full_name") if shutil.which("gh") else (1, "")
    return output.strip() if status == 0 else None


def label_state(args):
    """`--state` moves this branch's pull request, or `--pr`; `--paint` colours; the rest hand it on."""
    if args.paint:
        return states.paint_all()
    if args.runs:
        return runs.listed()
    if args.others:
        return others.others(branch.changed_paths(branch.default_branch()), here=repo_name())
    if args.merge_unblocking:
        return others.merge_unblocking(args.merge_unblocking, args.because)
    if args.pr:
        # only a hand-over or a take-over reads the description
        request = numbered(args.pr) if args.hand_over or args.take_over else {"number": args.pr}
    else:
        request = branch.pull_request(args.request)
    number = request.get("number") if isinstance(request, dict) else None
    if not number:
        print("No open pull request for this branch: book the ticket first, or pass --pr.")
        return 1
    if args.hand_over:
        return states.hand_over(number, request.get("body"))
    if args.take_over:
        return states.take_over(number, request.get("body"))
    return states.move(number, args.state)


def main(argv=None):
    args = parse(argv)
    if args.labelling:
        return label_state(args)
    if args.list:
        return checked(args)
    # 4486 first of all: one run per pull request, whichever tree it was started in
    run = runs.Run(runs.key(), list(sys.argv[1:] if argv is None else argv))
    held = run.claim()
    if held:
        return runs.refused(run.name, held)
    try:
        return checked(args, run)
    finally:
        run.release()


def checked(args, run=None):
    """The run itself, its steps told to `run`'s entry in the runs file."""
    core.BASIC = args.basic
    report = start_report(args)
    if run:
        report.watch = run.watch
    if args.whole and not args.list and not args.request:
        # 189 before the default branch is read, as it may be renamed here
        report.step("repository")
        repository.settle(report)
    base = branch.default_branch()
    # 4061 a conflict stops the run before anything else, and again before the parts; 4282 so does a full disk
    core.MERGE_GUARD = lambda guarded: merges(guarded, base, "still ")
    report.step(f"merges into {base}")
    if not args.list and not merges(report, base):
        return core.verdict(report) if args.whole else part_verdict(report, args)
    changed = branch.changed_paths(base)
    paths = core.code_paths(changed)
    # 4111 docs alone load no repo checks, so nothing of the build is even imported
    custom = None if args.docs else core.load_custom()
    if args.list:
        print("\n".join(listing(paths, custom, core.git("branch", "--show-current"))))
        return 0

    report.step("branch")
    request = branch.check(report, base, args.request) if args.whole or args.branch else None
    if run and isinstance(request, dict):
        run.update(pr=request.get("number"))
    # 3955 a pull request read from a file is one without gh, so its labels are left alone
    labelled = request if args.whole and not args.request else None
    if labelled:
        states.move(labelled["number"], "ready running")
    # 4282 a fault in the branch or the PR's words is quick to fix, so no minutes go into the parts
    if args.parts and report.failed:
        report.fail(", ".join(args.parts), ["not started: fix the branch's faults above first, they are quick"])
    elif args.parts and merges(report, base, "still "):
        check_parts(report, args.parts, changed, paths, custom, docs=args.docs)

    status = core.verdict(report) if args.whole else part_verdict(report, args)
    label = "done-basic" if args.basic else "done-full"
    if status == 0 and args.mark and request:
        return mark(request, label)
    # 3976 a marked PR that passes again is still done, so no state is left on it
    if labelled and status == 0 and states.marked(branch.label_names(labelled.get("labels"))):
        states.clear(labelled["number"])
    elif labelled:
        states.move(labelled["number"], states.after_run(status, core.PLATFORM))
    if status == 0 and args.whole and not args.mark:
        flag = " --basic" * args.basic + " --docs" * args.docs
        print(f"Mark it: {core.COMMAND}{flag} --mark, which labels it `{label}`")
    return status


def start_report(args):
    """4275 a whole run keeps what passes as it goes, and `--resume` skips what the one before passed."""
    if not args.whole or args.list:
        return core.Report()
    head, flags = core.git("rev-parse", "HEAD"), ["--basic"] * args.basic + ["--docs"] * args.docs
    resumed, before, moved, why = core.resumable(head, flags) if args.resume else ([], [], [], "")
    keep = core.progress_of(head, flags)
    report = core.Report(resumed=resumed, keep=keep, passed_before=before, moved=moved)
    report.keep(report)
    if why:
        report.warn("resume", why)
    return report


def check_parts(report, parts, changed, paths, custom, *, docs=False):
    """The parts asked for, on what the branch changed; with `docs`, only that it changed docs alone."""
    if not changed:
        report.fail("changes", ["the branch changes nothing yet"])
    elif docs and paths:
        report.fail("docs alone", [f"{path} is no doc" for path in paths] + [f"run {core.COMMAND} without --docs"])
    elif not paths:
        report.passed("docs alone", "no checks to run")
    elif pipeline.is_pipeline(core.git("branch", "--show-current")):
        pipeline.check(report, paths)
    else:
        for part in parts:
            report.step(part)
            PARTS[part].check(report, paths, custom)


def merges(report, base, again=""):
    """Whether HEAD merges into the default branch and the disk has room; either fault stops the run."""
    faults = branch.merge_faults(base)
    report.judge(f"{again}merges into {base}", faults)
    free = core.free_bytes()
    room = core.disk_faults(free)
    report.judge(f"{again}free disk", room, f"{free / 1024**3:.0f} GB")
    if not again:
        for warning in core.disk_warnings(free):
            report.warn("free disk", warning)
    return not faults and not room


def mark(request, label):
    """A draft marked ready, then labelled with the run that passed, `done-basic` or `done-full`."""
    number = str(request["number"])
    if not shutil.which("gh"):
        print(f"Mark #{number} ready, label it `{label}` and take its state off by hand: no gh here.")
        return 0
    if request.get("isDraft", request.get("draft")):
        status = core.run(["gh", "pr", "ready", number])[0]
        if status != 0 and branch.booked_here() == "cloud":
            # 3955 a cloud session's gh has no GraphQL, which `gh pr ready` needs; its proxy has this
            status = states.gh("-X", "POST", f"repos/{{owner}}/{{repo}}/pulls/{number}/ccr/ready_for_review")[0]
        if status != 0:
            return status
    return states.finish(number, label)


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
    # 4486 a stopped run raises, so its entry in the runs file is taken off on the way out
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
