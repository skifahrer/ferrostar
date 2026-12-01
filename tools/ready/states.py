"""The state a pull request is in, one label at a time from red to green, and where it was booked."""

import colorsys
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
NAMES = tuple(name for name, _ in STATES)
LABELS = STATES + MARKS
EVERY = LABELS + PLACES
PLACE_COLOURS = {"cloud": "a5d8ff", "mac": "f6f8fa", "local": "f6f8fa", "workflow": "d0d7de"}
AFTER_RUN = {0: "ready", 1: "bug fixing", 2: "waiting for mac"}


def after_run(status, platform):
    """The state a run leaves: passed, failed, or left for a machine this one is not."""
    # 3976 a Mac's leftovers (a Swift other than the SDK's) wait for CI, never for a Mac
    if status == 2 and platform == "darwin":
        return "waiting for ci"
    return AFTER_RUN[status]


def hls(hue, lightness, saturation):
    return "".join(f"{round(part * 255):02x}" for part in colorsys.hls_to_rgb(hue / 360, lightness, saturation))


# 3980 red to yellow, then round the wheel's far side to green, so no state passes for done
HUES = (0, 22, 38, 52, 290, 268, 248, 228, 210, 192, 182, 172)


def colour(name):
    """The label's hex colour: a state's place from red towards green, a mark green, a place its own."""
    if name in PLACE_COLOURS:
        return PLACE_COLOURS[name]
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
    """The pull request in `state`, every other state's label taken off."""
    if state not in NAMES:
        raise ValueError(f"`{state}` is not a state: {', '.join(NAMES)}")
    if not shutil.which("gh"):
        print(f"Label #{number} `{state}` by hand, and take its other state off: no gh here.")
        return 0
    return label(number, state, [name for name in current(number) if name in NAMES and name != state])


def finish(number, mark):
    """The pull request marked `done-basic` or `done-full`, its state label taken off."""
    return label(number, mark, [name for name in current(number) if name in NAMES])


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
    return warnings


def paint_all():
    """Every state, mark and place label in this repo, made or recoloured; 0 when all were."""
    return max(paint(name) for name, _ in EVERY)
