# Generated from nakedearth-maps/configs: edit there.
"""The open pull requests of the thirteen repos and configs, and merging one that unblocks the others."""

import json
import shutil

import core
import states

# 4584: by name alone, since repos move between owners; `owners` finds where each is now
REPOS = (
    "app-rikimaps",
    "sad7tfs9fnnsdfhdnsf8aosdnfladhsgfia76w4fhasdf",
    "ferrostar",
    "maplibre-native",
    "icons",
    "schemas",
    "traffic-signs",
    "si7yfb9sadytvds7yoado87fndosirnfaosdvadnoiaydnsghb",
    "app-core",
    "mapsons",
    "app-ui",
    "app-ios",
    "app-android",
    "configs",
)
NAMES = {
    "sad7tfs9fnnsdfhdnsf8aosdnfladhsgfia76w4fhasdf": "maptiles",
    "si7yfb9sadytvds7yoado87fndosirnfaosdvadnoiaydnsghb": "mapeditor-fe",
    "app-rikimaps": "rikimaps",
    "app-core": "maps-core",
    "icons": "mapicons",
    "app-ui": "ui",
    "app-ios": "ios",
    "app-android": "android",
}
# 13 a checkout cloned before a rename still calls its repo by the old name
FORMER = {"rikimaps": "app-rikimaps", "maps-core": "app-core", "mapicons": "icons"}
DONE = "done-full"
FLAGS = (states.TAKE_ME,)


def current(repo):
    """The name a repo, given as `name` or `owner/name`, carries on GitHub now."""
    name = repo.split("/")[-1]
    return FORMER.get(name, name)


def short(repo):
    """The name people use for a repo, given as `name` or `owner/name`."""
    name = current(repo)
    return NAMES.get(name, name)


def owners(here=None):
    """Each repo as `owner/name`: this checkout's, those gh can reach, else beside this one."""
    found = {}
    if here:
        found[current(here)] = here
    status, output = core.run(["gh", "api", "--paginate", "user/repos?per_page=100", "--jq", ".[].full_name"])
    for full in output.split() if status == 0 else []:
        found.setdefault(current(full), full)
    for name in REPOS:
        if name not in found and here:
            # a repo gh lists nowhere may still answer under this one's owner, or redirect
            moved = read(f"repos/{here.split('/')[0]}/{name}")
            if moved:
                found[name] = moved["full_name"]
    return {name: found.get(name) for name in REPOS}


def read(path):
    status, output = core.run(["gh", "api", path])
    return json.loads(output) if status == 0 and output.strip() else None


def line(pull, overlap=None):
    """One pull request as `--others` lists it: number, labels that tell where it is, title."""
    labels = [label["name"] for label in pull.get("labels", [])]
    shown = [name for name in labels if name in states.NAMES or name in (*states.RENAMED, *FLAGS)]
    draft = "draft, " if pull.get("draft") else ""
    same = f", {overlap} of your files" if overlap else ""
    return f"  #{pull['number']} [{draft}{', '.join(shown) or 'no state'}{same}] {pull['title']}"


def others(changed=(), here=None):
    """Every repo's open pull requests; in this one, how many of the branch's files each changes too."""
    if not shutil.which("gh"):
        print("No gh here: look at the open pull requests on GitHub.")
        return 1
    for name, repo in owners(here).items():
        pulls = read(f"repos/{repo}/pulls?state=open&per_page=100") if repo else None
        if pulls is None:
            print(f"{short(name)}: not readable here")
            continue
        print(f"{short(repo)}: {len(pulls)} open")
        for pull in pulls:
            overlap = None
            if repo == here and changed and pull["head"]["ref"] != core.git("branch", "--show-current"):
                files = read(f"repos/{repo}/pulls/{pull['number']}/files?per_page=100") or []
                overlap = len({entry["filename"] for entry in files} & set(changed))
            print(line(pull, overlap))
    return 0


def unblocking_faults(pull, because):
    """Why an agent may not merge `pull`: it must be ready, pass the full run and merge cleanly."""
    faults = []
    if not because.strip():
        faults.append("say with --because what it unblocks: the comment on the merge names it")
    if str(pull.get("state")).lower() != "open":
        faults.append("it is not open")
    if pull.get("draft", pull.get("isDraft")):
        faults.append("it is a draft: ready marks it ready first")
    if DONE not in {label["name"] for label in pull.get("labels", [])}:
        faults.append(f"it is not `{DONE}`: ready's full run has not passed on it")
    if pull.get("mergeable") is not True:
        faults.append("GitHub does not call it mergeable (yet): merge the default branch in, or ask again")
    return faults


def merge_unblocking(number, because):
    """4217 a ready, done-full PR that unblocks the others, merged by an agent, the reason commented."""
    if not shutil.which("gh"):
        print(f"Merge #{number} by hand: no gh here.")
        return 1
    pull = read(f"repos/{{owner}}/{{repo}}/pulls/{number}") or {}
    faults = unblocking_faults(pull, because)
    if faults:
        print(f"#{number} is not merged:")
        for fault in faults:
            print(f"    {fault}")
        return 1
    status, output = core.run(
        ["gh", "api", "-X", "PUT", f"repos/{{owner}}/{{repo}}/pulls/{number}/merge", "-f", "merge_method=merge"]
    )
    if status != 0:
        print(f"#{number} is not merged: {output.strip()}")
        return status
    comment = f"Merged automatically because {because.strip().rstrip('.')}.\n\n@skifahrer"
    core.run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "-f", f"body={comment}"])
    print(f"#{number} merged, and the reason commented on it.")
    return 0
