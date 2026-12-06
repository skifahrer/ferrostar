"""The open pull requests of all nine repos, and merging one that unblocks the others."""

import json
import shutil

import core
import states

REPOS = (
    "skifahrer/rikimaps",
    "tas9ftads9fasd08f7otadsf/sad7tfs9fnnsdfhdnsf8aosdnfladhsgfia76w4fhasdf",
    "skifahrer/ferrostar",
    "skifahrer/maplibre-native",
    "skifahrer/mapicons",
    "skifahrer/schemas",
    "skifahrer/traffic-signs",
    "tas9ftads9fasd08f7otadsf/si7yfb9sadytvds7yoado87fndosirnfaosdvadnoiaydnsghb",
    "blindspot-maps/maps-core",
)
NAMES = {
    "tas9ftads9fasd08f7otadsf/sad7tfs9fnnsdfhdnsf8aosdnfladhsgfia76w4fhasdf": "maptiles",
    "tas9ftads9fasd08f7otadsf/si7yfb9sadytvds7yoado87fndosirnfaosdvadnoiaydnsghb": "mapeditor-fe",
}
DONE = "done-full"
FLAGS = (states.TAKE_ME,)


def short(repo):
    return NAMES.get(repo, repo.split("/")[1])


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
    for repo in REPOS:
        pulls = read(f"repos/{repo}/pulls?state=open&per_page=100")
        if pulls is None:
            print(f"{short(repo)}: not readable here")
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
