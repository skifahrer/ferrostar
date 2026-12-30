# Generated from nakedearth-maps/configs: edit there.
"""The branch, its commits and the pull request's words: the rules every repo shares."""

import hashlib
import json
import os
import re
import shutil

import belongs
import core
import states
import versions

KINDS = ("feature", "bug", "bugfix", "hang", "perf", "plan", "docs", "dependency", "chore", "workflow", "action")
AUTHOR = "skifahrer <generator@mydevelops.com>"
SUBJECT = re.compile(r"^[a-z]+: (\d+) \S")
BOOKING = "chore: book ticket"
REVERT = re.compile(r'^Revert "(.*)"$')
NAMES_CLAUDE = re.compile(
    r"co-authored-by:\s*claude|claude-session:|claude\.ai/code|generated (?:with|by) \[?claude", re.IGNORECASE
)
MENTION = "@skifahrer"
BEFORE_READY = "Before ready:"
REQUEST_FIELDS = "number,title,body,mergeable,isDraft,state,labels"
# 3955 the session a cloud PR was booked in, which its description keeps; 3958 its link or its id
SESSION = re.compile(r"^Session: (?:https://claude\.ai/code/)?session_\w+\s*$", re.MULTILINE)
WHERE = ("cloud", "mac", "workflow")
# 4061 every agent reads CLAUDE.md whole, so its length is held below this
CLAUDE_MD_LINES = 180
# 13 what configs rendered into this repo, by each file's sha256
LOCK = ".configs-lock.json"
# 3891 `local`, the other repos' word for a Mac, counts as `mac`
SAME_PLACE = {"local": "mac"}


def branch_fault(branch, default="master"):
    kind, _, description = branch.partition("/")
    if branch in (default, "master", "main", ""):
        return "this is the default branch; work happens on `<kind>/<description>`"
    if kind not in KINDS or not description:
        return f"`{branch}` is not `<kind>/<description>`, kind one of {', '.join(KINDS)}"
    return None


def reverted(subject):
    """The subject a `git revert` commit's subject names, unwrapped as often as it was reverted."""
    while match := REVERT.match(subject):
        subject = match.group(1)
    return subject


def commit_faults(commits):
    """`commits` are (subject, author, body[, merge]). A merge, by anyone, and the booking commit pass.

    3629: another ticket's commit is the pull request this one is stacked on, merged in.
    """
    faults = []
    for subject, author, body, *merge in commits:
        short = subject[:60]
        if NAMES_CLAUDE.search(subject + "\n" + body):
            faults.append(f"`{short}` names Claude")
        # 3829 git revert names a commit so, and a pushed one is never renamed
        named = reverted(subject)
        # 207 a merge is known by its parents: a pushed one keeps whatever words it was given
        if named.startswith("Merge ") or any(merge):
            continue
        if author != AUTHOR:
            faults.append(f"`{short}` is by {author}, not {AUTHOR}")
        if named == BOOKING:
            continue
        if not SUBJECT.match(named):
            faults.append(f"`{short}` is not `<type>: <ticket> <sentence>`")
    return faults


def pull_request_faults(number, title, body):
    faults = []
    if not title.startswith(f"{number} "):
        faults.append(f"the title must be `{number} <sentence>`, it is `{title}`")
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    # 3955 a footer naming Claude after the mention only warns, so the mention is read before it
    while lines and (lines[-1] == "---" or NAMES_CLAUDE.search(lines[-1])):
        lines.pop()
    if not lines or not lines[0].startswith(BEFORE_READY):
        faults.append(f"the description must start `{BEFORE_READY}` and the checks to run")
    if not lines or lines[-1] != MENTION:
        faults.append(f"the description's last line must be {MENTION}")
    if not [line for line in lines if line != MENTION and not line.startswith(BEFORE_READY)]:
        faults.append("the description says nothing of what the pull request does")
    if NAMES_CLAUDE.search(title):
        faults.append("the title names Claude")
    return faults


def pull_request_warnings(body, place):
    """What ready names in the description without stopping: a cloud PR's session missing."""
    if place == "cloud" and not SESSION.search(body):
        return ["the description keeps no `Session:` line with the cloud session's link or id"]
    return []


def booked_here():
    """The label a PR booked on this machine carries: GitHub Actions and a cloud session say so."""
    # 3968 a workflow may run Claude too, so GITHUB_ACTIONS is asked first
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return "workflow"
    return "cloud" if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else "mac"


def label_names(labels):
    """Label names from gh's `{"name": …}` objects or the GitHub API's plain strings."""
    return {label["name"] if isinstance(label, dict) else label for label in labels or []}


def place_of(labels):
    """Where the PR says it was booked, by its one place label, or None."""
    found = {SAME_PLACE.get(name, name) for name in label_names(labels)} & set(WHERE)
    return found.pop() if len(found) == 1 else None


def label_faults(labels, here=None):
    """A PR carries one of WHERE: where it was booked, which may not be where ready runs."""
    found = {SAME_PLACE.get(name, name) for name in label_names(labels)} & set(WHERE)
    if len(found) == 1:
        return []
    if found:
        return [f"the PR is labelled {' and '.join(sorted(found))}: keep the one for where it was booked"]
    return [
        f"the PR has no `cloud`, `mac` (or `local`) or `workflow` label: one booked here is `{here or booked_here()}`"
    ]


def claude_md_faults(sizes):
    """`sizes` maps each CLAUDE.md to its line count; one of CLAUDE_MD_LINES or more is a fault."""
    return [
        f"{path} has {lines} lines, {CLAUDE_MD_LINES} or more: move detail to WORKFLOW.md, a skill or a doc"
        for path, lines in sorted(sizes.items())
        if lines >= CLAUDE_MD_LINES
    ]


def claude_md_sizes():
    """Each CLAUDE.md git tracks, by its line count in the tree."""
    sizes = {}
    for path in core.git("ls-files", "CLAUDE.md", "*/CLAUDE.md").splitlines():
        with open(os.path.join(core.ROOT, path), encoding="utf-8") as file:
            sizes[path] = sum(1 for _ in file)
    return sizes


def lock_faults(root):
    """13 each file the configs lock names that is missing or hashes otherwise: edited by hand."""
    path = os.path.join(root, LOCK)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as file:
            files = dict(json.load(file)["files"])
    except (ValueError, KeyError, TypeError):
        return [f"{LOCK} is not configs' lock: let the next sync write it again"]
    faults = []
    for name, expected in sorted(files.items()):
        full = os.path.join(root, name)
        if not os.path.isfile(full):
            faults.append(f"{name} is gone, yet configs syncs it: delete it in configs, not here")
            continue
        with open(full, "rb") as file:
            if hashlib.sha256(file.read()).hexdigest() != expected:
                faults.append(f"{name} differs from configs: edit it in configs (tools/ready/, shared/ or repos/)")
    return faults


def merge_faults(base):
    """The files HEAD conflicts in with the default branch as it is now on origin; none when it merges."""
    core.git("fetch", "--quiet", "origin", base)
    status, output = core.run(["git", "merge-tree", "--write-tree", "--name-only", f"origin/{base}", "HEAD"])
    if status == 0:
        return []
    # past the tree's id, the conflicting files until the blank line before git's messages
    lines = output.splitlines()
    files = lines[1 : lines.index("")] if "" in lines else lines[1:]
    where = f" in {', '.join(files)}" if files and status == 1 else f": {output.strip()[:200]}"
    return [f"conflicts with origin/{base}{where}", f"merge origin/{base} in (never rebase), fix, push, run again"]


def default_branch():
    ref = core.git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref.startswith("origin/"):
        return ref[len("origin/") :]
    head = core.git("ls-remote", "--symref", "origin", "HEAD").splitlines()
    if head and head[0].startswith("ref: refs/heads/"):
        return head[0][len("ref: refs/heads/") :].split("\t")[0]
    return "master"


def changed_paths(base):
    fork = core.git("merge-base", "HEAD", f"origin/{base}")
    return [path for path in core.git("diff", "--name-only", fork, "HEAD").splitlines() if path]


def imported_tips(base):
    """The tips this branch merged whose history shares nothing with the default branch."""
    merges = core.git("rev-list", "--first-parent", "--merges", "--parents", f"origin/{base}..HEAD")
    return [
        parent
        for line in merges.splitlines()
        for parent in line.split()[2:]
        if core.run(["git", "merge-base", f"origin/{base}", parent])[0] == 1
    ]


def commits_on_branch(base):
    # 53 an imported history keeps its authors and words: they were judged where written
    imported = [f"^{tip}" for tip in imported_tips(base)]
    raw = core.git("log", "--format=%s%x1f%an <%ae>%x1f%b%x1f%P%x1e", f"origin/{base}..HEAD", *imported)
    # Python's strip takes the separators for space, so an empty body loses its field.
    entries = [([part.strip() for part in entry.split("\x1f")] + ["", "", ""])[:4] for entry in raw.split("\x1e")]
    return [(subject, author, body, len(parents.split()) > 1) for subject, author, body, parents in entries if subject]


def pull_request(given=None):
    """The open pull request, from `given` (gh's or the GitHub API's JSON) or gh; "no gh" when neither can."""
    if given:
        with open(given) as file:
            return json.load(file)
    if not shutil.which("gh"):
        return "no gh"
    # 3955 REST, since a cloud session's gh serves no GraphQL and so no `gh pr view`
    head = core.git("branch", "--show-current")
    # 4584: a moved repo answers under its old owner, but its pulls match only the new one
    status, full = states.gh("repos/{owner}/{repo}", "--jq", ".full_name")
    owner = full.strip().split("/")[0] if status == 0 and full.strip() else "{owner}"
    status, output = core.run(["gh", "api", f"repos/{{owner}}/{{repo}}/pulls?state=open&head={owner}:{head}"])
    found = json.loads(output) if status == 0 and output.strip() else []
    return found[0] if found else None


def check(report, base, given=None):
    """The branch's name, that all is committed, pushed and merges, the PR's words and the commits."""
    branch = core.git("branch", "--show-current")
    fault = branch_fault(branch, base)
    report.judge("branch", [fault] if fault else [], branch)

    dirty = core.git("status", "--porcelain")
    report.judge("everything is committed", ["uncommitted: " + line for line in dirty.splitlines()])

    core.git("fetch", "--quiet", "origin")
    ahead = core.git("rev-parse", "HEAD") != core.git("rev-parse", "--verify", "--quiet", f"origin/{branch}")
    report.judge("everything is pushed", ["`git push origin HEAD` first"] if ahead else [])

    request = pull_request(given)
    if request == "no gh":
        report.leave(
            "pull request's words", f"no gh here: pass --request with `gh pr view --json {REQUEST_FIELDS}`'s answer"
        )
        request = None
    elif request is None or str(request.get("state")).upper() != "OPEN":
        report.fail("pull request", ["no open pull request for this branch: book the ticket first"])
        request = None
    else:
        body = request.get("body") or ""
        report.judge(
            "pull request's words",
            pull_request_faults(request["number"], request["title"], body) + label_faults(request.get("labels")),
            f"#{request['number']}",
        )
        for warning in pull_request_warnings(
            body, place_of(request.get("labels")) or booked_here()
        ) + states.state_warnings(label_names(request.get("labels")), place_of(request.get("labels"))):
            report.warn("pull request's words", warning)
    report.judge("commits", commit_faults(commits_on_branch(base)))
    report.judge("CLAUDE.md size", claude_md_faults(claude_md_sizes()), f"under {CLAUDE_MD_LINES} lines")
    locked = os.path.isfile(os.path.join(core.ROOT, LOCK))
    report.judge("synced files", lock_faults(core.ROOT), "as configs rendered them" if locked else "none yet")
    versions.check(report, f"origin/{base}")
    belongs.check(report, f"origin/{base}", (request or {}).get("body"))
    return request
