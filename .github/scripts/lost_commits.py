#!/usr/bin/env python3
"""Commits pushed to a merged pull request's branch that never reached the default branch."""

import json
import os
import re
import subprocess
import sys

# a pull request comment with this marker and the branch's tip says the tip was looked at
MARKER = re.compile(r"<!--\s*lost-commits checked:\s*([0-9a-f]{7,40})\s*-->")


def git(*args, check=True):
    """Git's output in the checkout, or None where `check` is off and git failed."""
    run = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if run.returncode != 0:
        if check:
            raise RuntimeError(f"git {' '.join(args)}: {run.stderr.strip()}")
        return None
    return run.stdout


def gh(path):
    """Every page of a GitHub REST list, through the gh CLI."""
    found, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        out = subprocess.run(
            ["gh", "api", f"{path}{sep}per_page=100&page={page}"], capture_output=True, text=True, check=True
        ).stdout
        batch = json.loads(out or "[]")
        found += batch
        if len(batch) < 100:
            return found
        page += 1


def merged_heads(pulls, repo):
    """The last merged pull request of each branch of this repository, by branch."""
    latest = {}
    for pr in pulls:
        head = pr.get("head") or {}
        if not pr.get("merged_at") or (head.get("repo") or {}).get("full_name") != repo:
            continue
        ref = head.get("ref")
        if ref not in latest or pr["merged_at"] > latest[ref]["merged_at"]:
            latest[ref] = pr
    return latest


def acknowledged(comments, tip):
    """Whether a comment marks this tip of the branch as looked at."""
    return any(
        match.group(1) and tip.startswith(match.group(1))
        for comment in comments
        for match in MARKER.finditer(comment.get("body") or "")
    )


def lost(default, ref, merged_sha):
    """The branch's commits that master never took, and whether merging them changes anything."""
    tip = f"origin/{ref}"
    late = git("rev-list", "--reverse", "--no-merges", tip, f"^origin/{default}", f"^{merged_sha}", check=False)
    if not late or not late.split():
        return [], None
    unique = {line[2:] for line in git("cherry", f"origin/{default}", tip).splitlines() if line.startswith("+ ")}
    commits = [sha for sha in late.split() if sha in unique]
    if not commits:
        return [], None
    run = subprocess.run(
        ["git", "merge-tree", "--write-tree", "--name-only", f"origin/{default}", tip],
        capture_output=True,
        text=True,
        check=False,
    )
    if run.returncode == 1:
        return commits, "conflicts with the default branch"
    if run.returncode != 0:
        raise RuntimeError(f"git merge-tree {tip}: {run.stderr.strip()}")
    changed = git("diff", "--name-only", f"origin/{default}", run.stdout.split()[0]).split()
    if not changed:
        return [], None
    return commits, f"changes {len(changed)} file{'s' * (len(changed) != 1)}"


def report(repo, default, pulls, comments_of, branches):
    """One line per merged pull request with lost commits, then its commits, indented."""
    lines = []
    for ref, pr in sorted(merged_heads(pulls, repo).items(), key=lambda kv: kv[1]["number"]):
        if ref == default or ref not in branches:
            continue
        commits, state = lost(default, ref, pr["head"]["sha"])
        if not commits:
            continue
        tip = branches[ref]
        if acknowledged(comments_of(pr["number"]), tip):
            continue
        lines.append(f"- #{pr['number']} `{ref}`: {len(commits)} commit{'s' * (len(commits) != 1)}, {state}")
        lines += [f"  - {git('log', '-1', '--format=%h %s', sha).strip()}" for sha in commits]
    return lines


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    default = os.environ.get("DEFAULT_BRANCH") or "master"
    git("fetch", "--quiet", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*")
    open_refs = {pr["head"]["ref"] for pr in gh(f"repos/{repo}/pulls?state=open")}
    branches = {}
    for line in git("for-each-ref", "--format=%(refname:strip=3) %(objectname)", "refs/remotes/origin").splitlines():
        name, sha = line.rsplit(" ", 1)
        if name not in ("HEAD", default) and name not in open_refs:
            branches[name] = sha
    lines = report(
        repo,
        default,
        gh(f"repos/{repo}/pulls?state=closed"),
        lambda number: gh(f"repos/{repo}/issues/{number}/comments"),
        branches,
    )
    head = (
        "Commits pushed to a merged pull request's branch that never reached "
        f"`{default}`. Bring each into a new pull request, or say on the merged one why not, with "
        "`<!-- lost-commits checked: <branch tip> -->` in the comment."
    )
    text = "\n".join([head, "", *lines]) if lines else f"No merged pull request lost a commit to `{default}`."
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as file:
            file.write(text + "\n")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
