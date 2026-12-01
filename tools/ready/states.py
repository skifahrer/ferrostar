"""The state a pull request is in: one label at a time, from one palette that runs red to green."""

import colorsys
import shutil
import urllib.parse

import core

# Worst first: the hue climbs from red to green along this order, the marks last.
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
)
MARKS = (
    ("basic", "tools/ready/ready.py --basic passed"),
    ("full", "tools/ready/ready.py passed"),
)
NAMES = tuple(name for name, _ in STATES)
LABELS = STATES + MARKS
# 3955 where the run ended decides the state it leaves: passed, failed, left for a Mac
AFTER_RUN = {0: "ready", 1: "bug fixing", 2: "waiting for mac"}


def colour(name):
    """The label's hex colour: its place in LABELS from red (hue 0) to green (hue 120)."""
    names = [label for label, _ in LABELS]
    hue = 120 * names.index(name) / (len(names) - 1)
    return "%02x%02x%02x" % tuple(round(part * 255) for part in colorsys.hls_to_rgb(hue / 360, 0.45, 0.75))


def describe(name):
    return dict(LABELS)[name]


def gh(*arguments):
    """`gh api` on this repo: REST, which a cloud session's gh serves and GraphQL is not."""
    return core.run(["gh", "api", *arguments])


def paint(name):
    """The label made, or recoloured, to its place in the palette."""
    fields = ["-f", f"color={colour(name)}", "-f", f"description={describe(name)}"]
    path = "repos/{owner}/{repo}/labels"
    if gh("-X", "PATCH", f"{path}/{urllib.parse.quote(name)}", *fields)[0] == 0:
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
    """The pull request marked `basic` or `full`, its state label taken off: nothing is left to do."""
    return label(number, mark, [name for name in current(number) if name in NAMES])


def state_warnings(labels):
    """A pull request in two states at once says neither; ready names it but does not stop."""
    states = [name for name in labels if name in NAMES]
    return [f"the PR is in {len(states)} states at once ({', '.join(states)}): keep one"] if len(states) > 1 else []


def paint_all():
    """Every state and mark label in this repo, made or recoloured; 0 when all were."""
    return max(paint(name) for name, _ in LABELS)
