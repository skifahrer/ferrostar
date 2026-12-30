# Generated from nakedearth-maps/configs: edit there.
"""The repository on GitHub kept tidy: `master` its one default branch, and no branch of a merged pull request."""

import json
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

import branch
import core
import states

DEFAULT = "master"
OLD = "main"
# 189 maplibre-native's nightly run merges these into master again and again
KEPT = ("upstream", "upstream-terrain")
# 189 other repos build from a `pin/` branch until they let go of it
KEPT_PREFIX = "pin/"
HERE = "repos/{owner}/{repo}"
HEAD = re.compile(r"^([0-9a-f]{40})\trefs/heads/(\S+)$", re.MULTILINE)
PULL = re.compile(r"^([0-9a-f]{40})\trefs/pull/(\d+)/head$", re.MULTILINE)
DELETED = re.compile(r"^-\t:refs/heads/(\S+)\t", re.MULTILINE)
BATCH = 50
READERS = 8
# 189 GitHub allows an hour 5000 requests, which every agent shares; the next run goes on
LOOKED_UP = 500


def read(path):
    """What the GitHub API answers, or None when it refuses."""
    status, output = states.gh(path)
    try:
        return json.loads(output) if status == 0 else None
    except ValueError:
        return None


def open_pulls():
    """Every open pull request, or None when they cannot all be read."""
    found = []
    for page in range(1, 100):
        pulls = read(f"{HERE}/pulls?state=open&per_page=100&page={page}")
        if pulls is None:
            return None
        found += pulls
        if len(pulls) < 100:
            break
    return found


def head_of(pull, full):
    """The name of the pull request's branch when it is one of `full`'s, else None: a fork's is not ours."""
    return pull["head"]["ref"] if (pull["head"].get("repo") or {}).get("full_name") == full else None


def ahead(base, head):
    """How many commits `head` holds that `base` lacks, or None when GitHub does not say."""
    return (read(f"{HERE}/compare/{base}...{head}") or {}).get("ahead_by")


def delete(tips):
    """Each branch deleted on origin if still at its tip; the names that went."""
    if not tips:
        return []
    # 189 the lease refuses a branch that somebody pushed to since it was judged
    leases = [f"--force-with-lease=refs/heads/{name}:{tip}" for name, tip in tips.items()]
    command = ["git", "push", "--porcelain", *leases, "origin", *[f":refs/heads/{name}" for name in tips]]
    return DELETED.findall(core.run(command)[1])


def names_old_alone(default):
    """The workflows that start on, or check out, `main` and never name `master`."""
    listed = core.git("grep", "-lwE", rf"(branches:.*|- |ref: *){OLD}", f"origin/{default}", "--", ".github/workflows")
    files = [line.split(":", 1)[1] for line in listed.splitlines() if line.startswith(f"origin/{default}:")]
    return [path for path in files if core.run(["git", "grep", "-qw", DEFAULT, f"origin/{default}", "--", path])[0]]


def to_master(tips, pulls):
    """`main` renamed to `master`, or merged into it, as the default branch; why not, else None."""
    core.git("fetch", "--quiet", "origin", f"+refs/heads/{OLD}:refs/remotes/origin/{OLD}")
    workflows = names_old_alone(OLD)
    if workflows:
        return f"`{OLD}` stays the default branch until {', '.join(workflows)} name `{DEFAULT}`"
    if DEFAULT not in tips:
        # GitHub's rename moves the default, the protection and the open pull requests along
        if states.gh("-X", "POST", f"{HERE}/branches/{OLD}/rename", "-f", f"new_name={DEFAULT}")[0] != 0:
            return f"GitHub refused to rename `{OLD}` to `{DEFAULT}` from here: an admin's machine can"
        return None
    if ahead(DEFAULT, OLD) != 0:
        merged = states.gh("-X", "POST", f"{HERE}/merges", "-f", f"base={DEFAULT}", "-f", f"head={OLD}")
        if merged[0] != 0:
            return f"`{OLD}` does not merge into `{DEFAULT}`: merge it by a pull request, then run again"
    if states.gh("-X", "PATCH", HERE, "-f", f"default_branch={DEFAULT}")[0] != 0:
        return f"GitHub refused to make `{DEFAULT}` the default branch from here: an admin's machine can"
    for pull in pulls:
        if pull["base"]["ref"] == OLD:
            states.gh("-X", "PATCH", f"{HERE}/pulls/{pull['number']}", "-f", f"base={DEFAULT}")
            pull["base"]["ref"] = DEFAULT
    return None


def without_old(report, tips, pulls, full):
    """`main` deleted beside a default `master` that holds all of it."""
    if any(OLD in (pull["base"]["ref"], head_of(pull, full)) for pull in pulls):
        report.warn("repository", f"`{OLD}` stays: an open pull request uses it")
        return
    lacking = ahead(DEFAULT, OLD)
    if lacking != 0:
        many = "commits GitHub could not count" if lacking is None else f"{lacking} commits"
        report.warn("repository", f"`{OLD}` holds {many} `{DEFAULT}` lacks: merge them by a pull request")
        return
    if delete({OLD: tips[OLD]}):
        report.passed("repository", f"`{OLD}` deleted, `{DEFAULT}` holds all of it")
    else:
        report.warn("repository", f"GitHub refused to delete `{OLD}` from here: a machine that may push it can")


def follow(default):
    """This checkout's idea of origin's default branch set to `default`."""
    if branch.default_branch() != default:
        core.git("fetch", "--quiet", "origin", f"+refs/heads/{default}:refs/remotes/origin/{default}")
        core.git("symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{default}")


def is_merged(pull, name, tip, full, default, *, inside):
    """Whether merging `pull` took the branch `name`, at `tip`, into the default branch."""
    if not pull.get("merged_at") or head_of(pull, full) != name:
        return False
    return inside or (pull["head"]["sha"] == tip and pull["base"]["ref"] in (default, OLD, DEFAULT))


def without_merged(tips, pulls, full, default):
    """Deletes the branches whose merged pull request holds all of them: (gone, refused, not looked at)."""
    used = {pull["base"]["ref"] for pull in pulls} | {head_of(pull, full) for pull in pulls}
    used |= {default, OLD, DEFAULT, *KEPT, core.git("branch", "--show-current")}
    asked = {}
    for sha, number in PULL.findall(core.run(["git", "ls-remote", "origin", "refs/pull/*/head"])[1]):
        asked.setdefault(sha, []).append(number)
    core.git("fetch", "--quiet", "origin")
    inside = core.git("for-each-ref", f"--merged=origin/{default}", "--format=%(objectname)", "refs/remotes/origin")
    inside = set(inside.split()) - {tips.get(default)}
    owner = full.split("/")[0]
    left = sorted(
        (name, tip)
        for name, tip in tips.items()
        if name not in used and not name.startswith(KEPT_PREFIX) and (tip in asked or tip in inside)
    )

    def judge(item):
        name, tip = item
        found = [read(f"{HERE}/pulls/{number}") for number in asked.get(tip, [])]
        # 189 a branch moved on after its merge is found by its name alone
        if tip in inside and not any(pull and head_of(pull, full) == name for pull in found):
            found += read(f"{HERE}/pulls?state=closed&per_page=100&head={owner}:{name}") or []
        return any(pull and is_merged(pull, name, tip, full, default, inside=tip in inside) for pull in found)

    gone = refused = looked = 0
    with ThreadPoolExecutor(READERS) as pool:
        while looked < min(len(left), LOOKED_UP):
            batch = left[looked : min(looked + BATCH, LOOKED_UP)]
            looked += len(batch)
            merged = {name: tip for (name, tip), yes in zip(batch, pool.map(judge, batch)) if yes}
            went = len(delete(merged))
            gone, refused = gone + went, refused + len(merged) - went
            # 189 a machine that may not delete is not asked to judge the rest in vain
            if merged and not went:
                break
    return gone, refused, len(left) - looked


def settle(report):
    """`master` made the one default branch and merged branches deleted; what may not be done only warns."""
    # 189 a workflow's token may do none of this, and its clone is thrown away
    if not shutil.which("gh") or os.environ.get("GITHUB_ACTIONS") == "true":
        return
    about = read(HERE)
    tips = {name: sha for sha, name in HEAD.findall(core.run(["git", "ls-remote", "--heads", "origin"])[1])}
    pulls = open_pulls()
    if not about or pulls is None or about["default_branch"] not in tips:
        report.warn("repository", "GitHub does not show its branches and pull requests here: nothing was tidied")
        return
    full, default = about["full_name"], about["default_branch"]
    if default == OLD:
        why = to_master(tips, pulls)
        if why:
            report.warn("repository", why)
        else:
            report.passed("repository", f"the default branch is now `{DEFAULT}`")
            default = DEFAULT
            tips = {name: sha for sha, name in HEAD.findall(core.run(["git", "ls-remote", "--heads", "origin"])[1])}
    follow(default)
    if default == DEFAULT and OLD in tips:
        without_old(report, tips, pulls, full)
    gone, refused, waiting = without_merged(tips, pulls, full, default)
    if refused:
        report.warn("merged branches", f"{refused} not deleted: origin refused it from here, or they moved meanwhile")
    if waiting:
        report.warn("merged branches", f"{waiting} more to look at: the next run that may delete goes on")
    if gone or not refused:
        report.passed("merged branches", f"{gone} deleted on origin" if gone else "none to delete on origin")
