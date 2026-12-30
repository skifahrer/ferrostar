# Generated from nakedearth-maps/configs: edit there.
"""What NakedEarth's repos hold that belongs in app-core: ready fails whatever a branch adds of it.

python3 tools/ready/belongs.py            # everything that still waits to be moved, file by file
"""

import json
import os
import re
import subprocess
import sys

import core

NAME = "belongs in app-core"
# what stays in this repo though it reads like the core's, each with its reason
STAYS = "tools/ready/custom/core_stays.json"
SHORTEST_WHY = 20
# the pull request says it too, so that no exception is made in silence
SAID = re.compile(rf"^Stays out of app-core (\S+): (.{{{SHORTEST_WHY},}})$", re.MULTILINE)
UNTOUCHED = "no platform"
# a path with an accent as it is, not quoted and escaped
PLAIN = ("-c", "core.quotepath=off")

TESTS = re.compile(r"(^|/)(\w*Tests|\w*Testing|test|androidTest)/|(^|/)Package\.swift$")
SWIFT_IMPORT = re.compile(
    r"^\s*(?:@\w+\s+)*(?:public |internal )?import (?:(?:struct|class|enum|func) )?(\w+)", re.MULTILINE
)
SWIFT_SHARED = {
    *("Foundation", "MapsCore", "MapsCoreShared", "NakedEarthUI", "NakedEarthSwiftUI", "NakedEarthBuiltIns"),
    *("Observation", "os", "OSLog"),
}
# Foundation's own background transfers and request hooks, which no core can hold
SWIFT_SYSTEM = re.compile(r"\bURLSession(?:Configuration|Download\w*|Task|DataDelegate|Delegate)?\b|\bURLProtocol\b")
KOTLIN_PLATFORM = re.compile(
    r"^import (?:android|androidx|com\.google|org\.maplibre|okhttp3|java\.net)\.", re.MULTILINE
)

# by a path only one repo has: where its code is, and which of it exists for the platform alone
REPOS = {
    "NakedEarth.xcodeproj": {"code": ("NakedEarth/",), "shell": ("NakedEarth/",)},
    "Sources/NakedEarthUI": {
        "code": ("Sources/", "Bridge/Sources/", "android/"),
        "shell": (),
    },
    "map/src/main/kotlin/com/nakedearthmaps/map": {
        "code": ("app/", "map/", "shell/"),
        "shell": ("app/", "map/", "shell/"),
    },
}

SIDES = r"(?:latitude|longitude|minLat|maxLat|minLon|maxLon)"
LINES = {
    "map maths": re.compile(
        r"\b(?:sin|cos|tan|asin|acos|atan2?|sinh|atanh|exp2|log2)\(|\b6_?3(?:71|78)(?:_?\d{3})?(?:\.\d+)?\b|\b85\.05\d*"
        r"|\b111_?(?:\d{3}|\d\.\d+)\b"
    ),
    "coordinates worked out": re.compile(
        rf"\.{SIDES}\b\)?\s*(?:[-+*/]|[<>]=?)\s*[\w.(]|[\w.)]\s*(?:[-+*/]|[<>]=?)\s*[\w.]+\.{SIDES}\b"
        rf"|\b(?:abs|min|max|coerceIn|coerceAtLeast|coerceAtMost)\([^)]*\.{SIDES}\b"
    ),
    "a format read or written": re.compile(
        r"\b(?:NSRegularExpression|Regex|XMLParser|DateFormatter|ISO8601DateFormatter|SimpleDateFormat"
        r"|DateTimeFormatter|XmlPullParser\w*)\b\s*[(.]|\.toRegex\(|\bJSONSerialization\.jsonObject\("
    ),
    "a layer judged": re.compile(r"\.(?:regionOverlay|sourceOverlay|rangePart|hiddenParts|sharedZoneID)\b"),
}
IMPORT_LINE = re.compile(r"^\s*(?:@\w+\s+)*(?:public |internal )?import ")

SWIFT_EXTENSION = re.compile(r"^\s*(?:(?:@?\w+)\s+)*?extension\s+([A-Z]\w*)", re.MULTILINE)
SWIFT_TYPE = re.compile(r"\b(?:struct|class|enum|protocol|actor|typealias)\s+([A-Z]\w*)")
KOTLIN_EXTENSION = re.compile(
    r"^\s*(?:(?:private|internal|public|inline)\s+)*fun\s+(?:<[^>]*>\s*)?([A-Z]\w*)[\w.<>?]*\.\w+\(", re.MULTILINE
)
KOTLIN_TYPE = re.compile(r"\b(?:class|interface|object|typealias)\s+([A-Z]\w*)")
# the core's types an app or app-ui is likeliest to add a rule to; any new one is added here
CORE_TYPES = re.compile(
    r"^(?:Map(?:Layer|Definition|Position|Camera\w*|Scene\w*|Overlay|Styles?|Style\w+|Insets)|Geo(?:Box|Point)"
    r"|Coordinate|Camera|Region(?:Shelf|Map)|ShelfPiece|StyleBuilder|StyleDefinition|TerrainDrape|Avalanche\w+"
    r"|Weather\w+|Station\w+|Saved\w+|Bulletin\w*Source|APIReading|EnergyTier|MapsCatalog|Catalog\w+)$"
)


def plain(text):
    """The code alone: comments out, the lines kept in their places."""
    text = re.sub(r"/\*.*?\*/", lambda found: "\n" * found.group().count("\n"), text, flags=re.DOTALL)
    return "\n".join(re.sub(r"(^|\s)//.*$", r"\1", line) for line in text.split("\n"))


def touches_the_platform(path, text):
    if path.endswith(".kt"):
        return bool(KOTLIN_PLATFORM.search(text))
    return bool(set(SWIFT_IMPORT.findall(text)) - SWIFT_SHARED or SWIFT_SYSTEM.search(text))


def found_in(path, text, repo, own):
    """{kind: how much of it} for one file; `own` are the types this repo declares."""
    code = plain(text)
    lines = [line for line in code.split("\n") if line.strip() and not IMPORT_LINE.match(line)]
    found = {kind: sum(bool(rule.search(line)) for line in lines) for kind, rule in LINES.items()}
    extension = KOTLIN_EXTENSION if path.endswith(".kt") else SWIFT_EXTENSION
    found["a core type extended"] = sum(
        name not in own and bool(CORE_TYPES.match(name)) for name in extension.findall(code)
    )
    if path.startswith(repo["shell"]) and not touches_the_platform(path, code):
        found[UNTOUCHED] = len(lines)
    return {kind: count for kind, count in found.items() if count}


def is_code(path, repo):
    return path.endswith((".swift", ".kt")) and path.startswith(repo["code"]) and not TESTS.search(path)


def survey(files, repo):
    """{path: {kind: count}} of `files`, {path: text}."""
    code = {path: text for path, text in files.items() if is_code(path, repo)}
    own = set()
    for path, text in code.items():
        own.update((KOTLIN_TYPE if path.endswith(".kt") else SWIFT_TYPE).findall(plain(text)))
    found = {path: found_in(path, text, repo, own) for path, text in code.items()}
    return {path: kinds for path, kinds in found.items() if kinds}


def words_of(path):
    """A file of this tree as text, empty where there is none."""
    full = os.path.join(core.ROOT, path)
    if not os.path.isfile(full):
        return ""
    with open(full, encoding="utf-8") as file:
        return file.read()


def repo_at(root=None):
    root = root or core.ROOT
    return next((held for path, held in REPOS.items() if os.path.exists(os.path.join(root, path))), None)


def in_tree(repo):
    found = {}
    for path in core.git(*PLAIN, "ls-files").splitlines():
        full = os.path.join(core.ROOT, path)
        if is_code(path, repo) and os.path.isfile(full):
            with open(full, encoding="utf-8") as file:
                found[path] = file.read()
    return found


def at(ref, repo):
    """The code as `ref` holds it, read in one go."""
    paths = [path for path in core.git(*PLAIN, "ls-tree", "-r", "--name-only", ref).splitlines() if is_code(path, repo)]
    asked = "".join(f"{ref}:{path}\n" for path in paths).encode()
    said = subprocess.run(
        ["git", "cat-file", "--batch"], cwd=core.ROOT, input=asked, capture_output=True, check=False
    ).stdout
    found, start = {}, 0
    for path in paths:
        end = said.index(b"\n", start)
        size = int(said[start:end].rsplit(b" ", 1)[1])
        found[path] = said[end + 1 : end + 1 + size].decode()
        start = end + 1 + size + 1
    return found


def renamed(base):
    """{new path: old path}: a file moved within the repo brings what it held."""
    listed = core.git(*PLAIN, "diff", "--name-status", "-M", "--diff-filter=R", base).splitlines()
    return {new: old for _, old, new in (line.split("\t") for line in listed)}


def stays_of(text):
    """{path: why}, or a fault in words."""
    try:
        held = json.loads(text or "{}")
    except ValueError as fault:
        return {}, [f"{STAYS} is no JSON: {fault}"]
    if not isinstance(held, dict) or not all(isinstance(why, str) for why in held.values()):
        return {}, [f"{STAYS} is not {{path: why}}"]
    return held, [f"{STAYS}: {path} says too little of why" for path, why in held.items() if len(why) < SHORTEST_WHY]


def stays_faults(now, before, survey_now, body):
    """An exception is new only with its line in the pull request, and goes once nothing needs it."""
    said = dict(SAID.findall((body or "").replace("\r\n", "\n")))
    faults = [f"{STAYS}: {path} needs no exception, take it out" for path in now if path not in survey_now]
    return faults + [
        f"{path} is newly kept out of app-core: the pull request needs `Stays out of app-core {path}: <why>`"
        for path in now
        if path in survey_now and path not in before and path not in said
    ]


def added(now, before, stays, moved=None):
    """What a branch adds that belongs in app-core, against what its base held."""
    faults = []
    for path, kinds in sorted(now.items()):
        if path in stays:
            continue
        held = before.get((moved or {}).get(path, path), {})
        for kind, count in kinds.items():
            was = held.get(kind, 0)
            if count <= was:
                continue
            if kind == UNTOUCHED:
                grown = f"grew from {was} to {count} lines" if was else f"{count} lines"
                faults.append(f"{path}: {grown} that need nothing of the platform")
            else:
                faults.append(f"{path}: {kind}, {count} times" + (f" for {was} before" if was else ""))
    return faults


def told(faults):
    if not faults:
        return []
    return [
        *faults,
        "a rule, format, parse or calculation goes to app-core, a screen's words to app-ui: move it, then the pin",
    ]


def check(report, base, body=""):
    """Ready's part: nothing in a repo that is none of NakedEarth's."""
    repo = repo_at()
    if repo is None:
        return
    now, before = survey(in_tree(repo), repo), survey(at(base, repo), repo)
    stays, faults = stays_of(words_of(STAYS))
    shown = subprocess.run(["git", "show", f"{base}:{STAYS}"], cwd=core.ROOT, capture_output=True, check=False)
    kept_before = stays_of(shown.stdout.decode())[0] if shown.returncode == 0 else {}
    faults += stays_faults(stays, kept_before, now, body)
    left = [path for path in now if path not in stays]
    report.judge(NAME, faults + told(added(now, before, stays, renamed(base))), "nothing added")
    if left:
        report.warn(NAME, f"{len(left)} files still hold what belongs in app-core: tools/ready/belongs.py lists them")


def main():
    repo = repo_at()
    if repo is None:
        print("none of NakedEarth's repos: nothing is held to app-core here")
        return 0
    stays = stays_of(words_of(STAYS))[0]
    found = survey(in_tree(repo), repo)
    for path, kinds in sorted(found.items()):
        what = ", ".join(
            f"{count} lines without the platform" if kind == UNTOUCHED else f"{kind} ({count})"
            for kind, count in kinds.items()
        )
        print(f"{'stays' if path in stays else 'moves'}  {path}: {stays.get(path) or what}")
    print(f"{len([path for path in found if path not in stays])} files hold what belongs in app-core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
