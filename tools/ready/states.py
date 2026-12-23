# Generated from nakedearth-maps/configs: edit there.
"""The state a pull request is in, one label at a time from red to green, where it was booked, and `take me`."""

import colorsys
import re
import shutil
import urllib.parse

import core

# Worst first: the colour moves from red towards green along this order; the marks are the greens.
STATES = (
    ("blocked", "waits on something outside this pull request"),
    ("bug fixing", "ready or CI found a fault, being fixed"),
    ("booked", "the ticket is booked, coding has not started"),
    ("investigating", "finding out what is wrong or what to do"),
    ("coding", "the change and its tests are being written"),
    ("coded", "the code is written, its checks not yet run"),
    ("testing", "tests are running"),
    ("benchmarking", "benchmarks are running"),
    ("ready", "waiting for tools/ready/ready.py"),
    ("ready running", "tools/ready/ready.py is running"),
    ("waiting for mac", "what is left needs a Mac runner"),
    ("waiting for ci", "a Mac ran all it can; CI or another machine runs the rest"),
)
MARKS = (
    ("done-basic", "tools/ready/ready.py --basic passed"),
    ("done-full", "tools/ready/ready.py passed"),
)
# 3968 the marks' old names, renamed in place so the PRs they are on keep them
RENAMED = {"done-basic": "basic", "done-full": "full"}
PLACES = (
    ("cloud", "booked in a cloud session"),
    ("mac", "booked on a Mac"),
    ("local", "booked on a Mac"),
    ("workflow", "opened by a GitHub workflow"),
)
TAKE_ME = "take me"
FLAGS = ((TAKE_ME, "not done: another agent continues it from its Continuation section"),)
NAMES = tuple(name for name, _ in STATES)
MARK_NAMES = tuple(name for name, _ in MARKS)
LABELS = STATES + MARKS
EVERY = LABELS + PLACES + FLAGS
PLACE_COLOURS = {"cloud": "a5d8ff", "mac": "f6f8fa", "local": "f6f8fa", "workflow": "d0d7de"}
FLAG_COLOURS = {TAKE_ME: "1f2328"}
# 4055 what was done, what is left and the next step, for whoever takes the PR over
CONTINUATION = re.compile(r"^Continuation:.*?(?=\n\s*\n|\Z)", re.MULTILINE | re.DOTALL)
AFTER_RUN = {0: "ready", 1: "bug fixing", 2: "waiting for mac"}
# the code is changing again, so what ready passed no longer holds and nothing may merge it
WORKING = ("bug fixing", "investigating", "coding", "coded")


def after_run(status, platform):
    """The state a run leaves: passed, failed, or left for a machine this one is not."""
    # 3976 a Mac's leftovers (a Swift other than the SDK's) wait for CI, never for a Mac
    if status == 2 and platform == "darwin":
        return "waiting for ci"
    return AFTER_RUN[status]


def hls(hue, lightness, saturation):
    return "".join(f"{round(part * 255):02x}" for part in colorsys.hls_to_rgb(hue / 360, lightness, saturation))


# 4055 a traffic light: red through amber to yellow-green, and only the marks full green
HUES = (0, 8, 15, 23, 31, 38, 46, 53, 61, 69, 76, 84)


def colour(name):
    """The label's hex colour: a state's place from red towards green, a mark green, a place its own."""
    if name in PLACE_COLOURS:
        return PLACE_COLOURS[name]
    if name in FLAG_COLOURS:
        return FLAG_COLOURS[name]
    if name in RENAMED:
        return hls(125, 0.6, 0.5) if name == "done-basic" else hls(120, 0.36, 0.6)
    return hls(HUES[NAMES.index(name)], 0.5, 0.72)


def describe(name):
    return dict(EVERY)[name]


def gh(*arguments):
    """`gh api` on this repo: REST, which a cloud session's gh serves and GraphQL is not."""
    return core.run(["gh", "api", *arguments])


def paint(name):
    """The label made, or recoloured, to its place in the palette."""
    fields = ["-f", f"color={colour(name)}", "-f", f"description={describe(name)}"]
    path = "repos/{owner}/{repo}/labels"
    if gh("-X", "PATCH", f"{path}/{urllib.parse.quote(name)}", *fields)[0] == 0:
        return 0
    old = RENAMED.get(name)
    if old and gh("-X", "PATCH", f"{path}/{urllib.parse.quote(old)}", "-f", f"new_name={name}", *fields)[0] == 0:
        return 0
    return gh(path, "-f", f"name={name}", *fields)[0]


def current(number):
    status, output = gh(f"repos/{{owner}}/{{repo}}/issues/{number}/labels", "--jq", ".[].name")
    return [line for line in output.splitlines() if line] if status == 0 else []


def label(number, name, dropped):
    """`name` on the pull request, the `dropped` states it had taken off; 0 when all went."""
    path = f"repos/{{owner}}/{{repo}}/issues/{number}/labels"
    paint(name)
    status = gh(path, "-f", f"labels[]={name}")[0]
    for old in dropped:
        status = max(status, gh("-X", "DELETE", f"{path}/{urllib.parse.quote(old)}")[0])
    return status


def move(number, state):
    """The pull request in `state`, every other state's label taken off; a WORKING one unmarks it."""
    if state not in NAMES:
        raise ValueError(f"`{state}` is not a state: {', '.join(NAMES)}")
    working = state in WORKING
    if not shutil.which("gh"):
        undo = ", take `done-basic` and `done-full` off and make it a draft" if working else ""
        print(f"Label #{number} `{state}` by hand, and take its other state off{undo}: no gh here.")
        return 0
    off = [name for name in NAMES if name != state] + list(MARK_NAMES if working else ())
    dropped = [name for name in current(number) if name in off]
    status = label(number, state, dropped)
    return max(status, to_draft(number)) if working else status


def to_draft(number):
    """The pull request made a draft again, so it cannot be merged; 0 when it already is one."""
    status, output = gh(f"repos/{{owner}}/{{repo}}/pulls/{number}", "--jq", ".draft")
    if status == 0 and output.strip() == "true":
        return 0
    if core.run(["gh", "pr", "ready", "--undo", str(number)])[0] == 0:
        return 0
    # a cloud session's gh has no GraphQL, which `gh pr ready --undo` needs; its proxy has this
    return gh("-X", "POST", f"repos/{{owner}}/{{repo}}/pulls/{number}/ccr/convert_to_draft")[0]


def finish(number, mark):
    """The pull request marked `done-basic` or `done-full`, its state label and `take me` taken off."""
    return label(number, mark, [name for name in current(number) if name in NAMES or name == TAKE_ME])


def continuation(body):
    """The description's `Continuation:` paragraph, or None."""
    found = CONTINUATION.search(body or "")
    return found.group(0).strip() if found else None


def hand_over(number, body):
    """The pull request labelled `take me`, once its description says how to continue."""
    if not continuation(body):
        print(f"#{number} is not handed over: its description needs a `Continuation:` paragraph first.")
        return 1
    if not shutil.which("gh"):
        print(f"Label #{number} `{TAKE_ME}` by hand: no gh here.")
        return 0
    paint(TAKE_ME)
    return gh(f"repos/{{owner}}/{{repo}}/issues/{number}/labels", "-f", f"labels[]={TAKE_ME}")[0]


def take_over(number, body):
    """`take me` taken off the pull request, and its continuation shown to the one taking it."""
    print(continuation(body) or f"#{number} has no `Continuation:` paragraph: read its commits and description.")
    if not shutil.which("gh"):
        print(f"Take `{TAKE_ME}` off #{number} by hand: no gh here.")
        return 0
    if TAKE_ME not in current(number):
        return 0
    return gh("-X", "DELETE", f"repos/{{owner}}/{{repo}}/issues/{number}/labels/{urllib.parse.quote(TAKE_ME)}")[0]


def marked(labels):
    """Whether ready has marked the pull request done, basic or full."""
    return any(name in RENAMED for name in labels)


def clear(number):
    """Every state label taken off, for a marked pull request that a passing run left done."""
    if not shutil.which("gh"):
        return 0
    path = f"repos/{{owner}}/{{repo}}/issues/{number}/labels"
    return max(
        [0] + [gh("-X", "DELETE", f"{path}/{urllib.parse.quote(name)}")[0] for name in current(number) if name in NAMES]
    )


def state_warnings(labels, place=None):
    """Two states at once, or a Mac's PR waiting for a Mac; ready names them but does not stop."""
    states = [name for name in labels if name in NAMES]
    warnings = [f"the PR is in {len(states)} states at once ({', '.join(states)}): keep one"] if len(states) > 1 else []
    if place == "mac" and "waiting for mac" in states:
        warnings.append("a PR booked on a Mac waits for no Mac: `waiting for ci`, or run ready there")
    if TAKE_ME in labels:
        warnings.append(f"the PR is labelled `{TAKE_ME}`: take it over with --take-over, which reads its continuation")
    return warnings


def paint_all():
    """Every state, mark, place and flag label in this repo, made or recoloured; 0 when all were."""
    return max(paint(name) for name, _ in EVERY)
