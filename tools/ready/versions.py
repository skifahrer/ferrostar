# Generated from nakedearth-maps/configs: edit there.
"""The engine, core and styles both apps run, as configs names them once for all (configs #160).

python3 tools/ready/versions.py            # what this repo holds against what configs names
python3 tools/ready/versions.py --release  # for a version tag: fails while anything is behind
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

import core

NAME = "shared versions"
# where this repo writes each version: {"engine-ios": {"file": …, "release": a regex, "sum": …}}
PLACES = "tools/ready/custom/versions.json"
# in place of a regex: the file's own sum is the version, as of a style one app draws and one copies
WHOLE = "sha256"
CONTENTS = "repos/nakedearth-maps/configs/contents/versions.json"
SOURCE = ["gh", "api", "-H", "Accept: application/vnd.github.raw", CONTENTS]


class PlaceError(Exception):
    """A version is not where this repo says it is written."""


def places(root=core.ROOT):
    """Where this repo writes its versions; empty for one that runs none of them."""
    path = os.path.join(root, PLACES)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def named():
    """What configs' default branch names, or None where it cannot be asked."""
    status, output = core.run(SOURCE)
    try:
        found = json.loads(output) if status == 0 else None
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def held(where, read):
    """Each version as written: `read` gives a file's text, None where there is none."""
    found = {}
    for name, place in where.items():
        text = read(place["file"])
        parts = {}
        for part, pattern in place.items():
            if part == "file":
                continue
            if pattern == WHOLE and text is not None:
                parts[part] = hashlib.sha256(text.encode()).hexdigest()
                continue
            match = re.search(pattern, text or "")
            if not match:
                raise PlaceError(f"{name}: no {part} in {place['file']} ({PLACES})")
            parts[part] = match.group(1)
        found[name] = parts
    return found


def in_tree(path):
    try:
        with open(os.path.join(core.ROOT, path), encoding="utf-8", newline="") as file:
            return file.read()
    except OSError:
        return None


def at(ref):
    """A reader of files as `ref` holds them."""

    def read(path):
        shown = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=core.ROOT, capture_output=True, check=False)
        return shown.stdout.decode() if shown.returncode == 0 else None

    return read


def differences(now, wanted):
    """Each version held otherwise than named, and why, in words."""
    found = {}
    for name, parts in now.items():
        want = wanted.get(name)
        if want is None:
            found[name] = f"{name}: configs' versions.json does not name it"
            continue
        off = [part for part, value in parts.items() if want.get(part) != value]
        if off:
            told = ", ".join(f"{part} {parts[part][:20]} for {str(want.get(part))[:20]}" for part in off)
            found[name] = f"{name}: {told}"
    return found


def judged(now, before, wanted):
    """(faults, warnings): a version moved here must be the named one, one left alone may be behind."""
    off = differences(now, wanted)
    moved = {name for name in now if before.get(name) != now[name]}
    faults = [f"{why}, which configs names" for name, why in off.items() if name in moved]
    if faults:
        faults.append("both apps run one version: change versions.json in configs first, then each app's pin")
    behind = [why for name, why in off.items() if name not in moved]
    return faults, [f"{why}, which configs names: its own pull request moves it" for why in behind]


def check(report, base):
    """Ready's part: nothing in a repo that writes none of the versions."""
    where = places()
    if not where:
        return
    try:
        now = held(where, in_tree)
    except PlaceError as fault:
        report.fail(NAME, [str(fault)])
        return
    try:
        before = held(where, at(base))
    except PlaceError:
        before = {}
    wanted = named()
    if wanted is None:
        why = "configs' versions.json could not be asked (gh, network): nothing was compared"
        if before == now:
            report.warn(NAME, why)
        else:
            report.leave(NAME, why + ", and this branch moves a version")
        return
    faults, warnings = judged(now, before, wanted)
    for warning in warnings:
        report.warn(NAME, warning)
    report.judge(NAME, faults, "as configs names them" if not warnings else "none moved here")


def release_faults():
    """Why no version may be tagged: something behind, or no way to know."""
    where = places()
    if not where:
        return [f"{PLACES} is missing: nothing says which versions this app runs"]
    wanted = named()
    if wanted is None:
        return ["configs' versions.json could not be asked (gh, network), so nothing says both apps are alike"]
    try:
        return list(differences(held(where, in_tree), wanted).values())
    except PlaceError as fault:
        return [str(fault)]


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", action="store_true", help="fail while a version is behind, or cannot be asked")
    args = parser.parse_args(arguments)
    found = release_faults()
    for fault in found:
        print(f"✘ {fault}")
    if not found:
        print("✔ every version is the one configs names")
    return 1 if found and args.release else 0


if __name__ == "__main__":
    sys.exit(main())
