#!/usr/bin/env python3
# Generated from nakedearth-maps/configs: edit there.
"""Tests for ready's shared files, the same in all thirteen repos as the files they test.

python3 tools/ready/test/test_ready.py
"""

import colorsys
import hashlib
import importlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
branch = importlib.import_module("branch")
core = importlib.import_module("core")
ready = importlib.import_module("ready")
states = importlib.import_module("states")
pipeline = importlib.import_module("pipeline")
others = importlib.import_module("others")
runs = importlib.import_module("runs")
versions = importlib.import_module("versions")
belongs = importlib.import_module("belongs")
repository = importlib.import_module("repository")

# 4275 a whole run keeps its progress; the tests' runs keep theirs away from the real one
SCRATCH = tempfile.TemporaryDirectory()
core.PROGRESS = os.path.join(SCRATCH.name, "progress.json")
# 4486 and the runs they claim stay out of the home folder's runs file
runs.FILE = os.path.join(SCRATCH.name, "runs", "runs.json")
# 189 and no run a test starts tidies the real repository
SETTLE = repository.settle
repository.settle = lambda _report: None

BY = branch.AUTHOR
GB = 1024**3
GOOD_BODY = "Before ready: tools/ready.py --mark\n\nOpens the store in memory.\n\n@skifahrer\n"


class JudgingTests(unittest.TestCase):
    """3199: what the command calls a fault, with nothing run."""

    def test_a_branch_is_kind_and_description(self):
        self.assertIsNone(branch.branch_fault("bug/buildings-stand-at-zoom-17"))
        # 3538 a hang fix books on a hang branch
        self.assertIsNone(branch.branch_fault("hang/tones-off-main"))
        # 3981 bugfix/ beside bug/, and docs/ and plan/ as before
        for kind in ("bugfix", "docs", "plan"):
            with self.subTest(kind):
                self.assertIsNone(branch.branch_fault(f"{kind}/the-store-opens"))
        for wrong in ("master", "main", "", "claude/fix-things", "bug/", "buildings"):
            with self.subTest(wrong):
                self.assertIsNotNone(branch.branch_fault(wrong))

    # 3728 a repo whose default branch has another name
    def test_the_default_branch_by_any_name_is_no_work_branch(self):
        self.assertIsNotNone(branch.branch_fault("feature/icons", default="feature/icons"))

    def test_a_commit_carries_the_type_and_the_ticket(self):
        good = [
            ("fix: 3199 The store opens", BY, ""),
            ("chore: book ticket", BY, ""),
            ("Merge remote-tracking branch 'origin/master' into bug/x", BY, ""),
        ]
        self.assertEqual(branch.commit_faults(good), [])
        self.assertEqual(len(branch.commit_faults([("The store opens", BY, "")])), 1)
        self.assertEqual(len(branch.commit_faults([("fix: the store opens", BY, "")])), 1)

    # 3629 a stacked pull request carries the commits of the one it builds on
    def test_a_commit_of_another_ticket_passes_as_stacked_work(self):
        self.assertEqual(branch.commit_faults([("fix: 3100 The store opens", BY, "")]), [])

    # 3629 a merge is git's, whoever ran it; it may still not name Claude
    def test_a_merge_by_somebody_else_passes_unless_it_names_claude(self):
        merge = "Merge remote-tracking branch 'origin/master' into feature/x"
        self.assertEqual(branch.commit_faults([(merge, "Someone <a@b.c>", "")]), [])
        named = "Co-Authored-By: Claude <noreply@anthropic.com>"
        self.assertEqual(len(branch.commit_faults([(merge, "Someone <a@b.c>", named)])), 1)

    # 207 a merge pushed with words of its own still passes, known by its parents
    def test_a_merge_with_any_subject_passes(self):
        self.assertEqual(branch.commit_faults([("chore: merge a branch in", BY, "", True)]), [])
        self.assertEqual(len(branch.commit_faults([("chore: merge a branch in", BY, "", False)])), 1)

    # 3829 git revert writes Revert "<subject>", and a pushed one stays
    def test_a_revert_passes_as_the_commit_it_reverts_would(self):
        twice = 'Revert "Revert "fix: 3199 The store opens""'
        for subject in ('Revert "fix: 3199 The store opens"', twice, 'Revert "chore: book ticket"'):
            with self.subTest(subject):
                self.assertEqual(branch.commit_faults([(subject, BY, "")]), [])
        self.assertEqual(len(branch.commit_faults([('Revert "The store opens"', BY, "")])), 1)
        faults = branch.commit_faults([('Revert "fix: 3199 It opens"', "Someone <a@b.c>", "")])
        self.assertEqual(len(faults), 1)

    def test_a_commit_by_somebody_else_is_a_fault(self):
        faults = branch.commit_faults([("fix: 3199 The store opens", "Someone <a@b.c>", "")])
        self.assertEqual(len(faults), 1)

    def test_a_commit_that_names_claude_is_a_fault(self):
        for body in (
            "Co-Authored-By: Claude <noreply@anthropic.com>",
            "Claude-Session: https://claude.ai/code/session_1",
            "Generated with [Claude Code](https://claude.com/claude-code)",
        ):
            with self.subTest(body):
                self.assertEqual(len(branch.commit_faults([("fix: 3199 It opens", BY, body)])), 1)

    def test_a_pull_request_has_its_number_its_words_and_its_mention(self):
        self.assertEqual(branch.pull_request_faults(3199, "3199 The store opens", GOOD_BODY), [])
        self.assertEqual(len(branch.pull_request_faults(3199, "The store opens", GOOD_BODY)), 1)
        no_mention = GOOD_BODY.replace("@skifahrer", "")
        self.assertEqual(len(branch.pull_request_faults(3199, "3199 The store opens", no_mention)), 1)
        self.assertEqual(len(branch.pull_request_faults(3199, "3199 Generated with Claude", GOOD_BODY)), 1)

    # 3955 Claude in the description is named, and the pull request can still be ready
    def test_claude_in_the_description_is_a_warning(self):
        named = GOOD_BODY.replace("@skifahrer", "🤖 Generated with [Claude Code](https://claude.com)\n\n@skifahrer")
        self.assertEqual(branch.pull_request_faults(3199, "3199 The store opens", named), [])
        # 3958 a mention of Claude no longer warns
        self.assertEqual(branch.pull_request_warnings(named, "mac"), [])

    # 3955 a cloud PR keeps its session's link, which alone is no warning; 3958 or its id alone
    def test_a_cloud_description_keeps_its_session(self):
        # 3976 the PR's place label decides, not the machine ready runs on
        self.assertEqual(branch.place_of([{"name": "mac"}, {"name": "done-full"}]), "mac")
        self.assertEqual(branch.place_of(["local"]), "mac")
        self.assertIsNone(branch.place_of(["cloud", "mac"]))
        session = GOOD_BODY.replace("@skifahrer", "Session: https://claude.ai/code/session_01J3\n\n@skifahrer")
        self.assertEqual(branch.pull_request_warnings(session, "cloud"), [])
        bare = GOOD_BODY.replace("@skifahrer", "Session: session_01J3\n\n@skifahrer")
        self.assertEqual(branch.pull_request_warnings(bare, "cloud"), [])
        other = GOOD_BODY.replace("@skifahrer", "Session: https://example.com/session_01J3\n\n@skifahrer")
        self.assertEqual(len(branch.pull_request_warnings(other, "cloud")), 1)
        self.assertEqual(branch.pull_request_warnings(GOOD_BODY, "mac"), [])
        self.assertEqual(len(branch.pull_request_warnings(GOOD_BODY, "cloud")), 1)

    # 3728 the next agent learns from the first line what to run before ready
    def test_a_description_starts_with_the_checks_to_run_before_ready(self):
        body = "Opens the store in memory.\n\n@skifahrer"
        self.assertEqual(len(branch.pull_request_faults(3199, "3199 The store opens", body)), 1)

    # 3728 a `Before ready:` line alone says nothing of the work
    def test_a_description_says_what_the_pull_request_does(self):
        body = "Before ready: nothing, docs only.\n\n@skifahrer"
        self.assertEqual(len(branch.pull_request_faults(3199, "3199 The store opens", body)), 1)

    # 3889 a PR says by its label whether it was booked in a cloud session or on a Mac
    def test_a_pull_request_carries_one_of_cloud_and_mac(self):
        self.assertEqual(branch.label_faults(["cloud"]), [])
        self.assertEqual(branch.label_faults([{"name": "mac"}, {"name": "bug"}]), [])
        self.assertEqual(len(branch.label_faults([])), 1)
        self.assertEqual(len(branch.label_faults(["cloud", "mac"])), 1)

    # 3891 `local`, as the other repos label a Mac, is `mac`, alone or beside it
    def test_local_counts_as_mac(self):
        self.assertEqual(branch.label_faults(["local"]), [])
        self.assertEqual(branch.label_faults([{"name": "local"}, {"name": "mac"}]), [])
        self.assertEqual(len(branch.label_faults(["cloud", "local"])), 1)

    # 3968 a PR a workflow opened says so, and is still one place
    def test_workflow_is_a_place(self):
        self.assertEqual(branch.label_faults(["workflow"]), [])
        self.assertEqual(len(branch.label_faults(["workflow", "cloud"])), 1)
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CLAUDE_CODE_REMOTE": "true"}):
            self.assertEqual(branch.booked_here(), "workflow")

    # 3889 the missing label is named for where this machine is; 3968 whether CI runs it or not
    def test_a_missing_label_names_the_one_for_this_machine(self):
        self.assertIn("`cloud`", branch.label_faults(None, here="cloud")[0].split(":")[-1])
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "", "CLAUDE_CODE_REMOTE": "true"}):
            self.assertEqual(branch.booked_here(), "cloud")
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "", "CLAUDE_CODE_REMOTE": ""}):
            self.assertEqual(branch.booked_here(), "mac")

    # 3745 the footer the GitHub tools add names Claude as well; 3958 which no longer warns
    def test_the_github_tools_footer_names_claude(self):
        footer = "It opens.\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n\n@skifahrer"
        self.assertEqual(branch.pull_request_warnings("Before ready: x\n\n" + footer, "mac"), [])

    # 3955 the footer the GitHub tools put after the mention does not hide it
    def test_a_footer_after_the_mention_is_no_fault(self):
        footer = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n"
        self.assertEqual(branch.pull_request_faults(3199, "3199 The store opens", GOOD_BODY + footer), [])
        self.assertEqual(len(branch.pull_request_faults(3199, "3199 The store opens", "Before ready: x" + footer)), 2)
        self.assertTrue(branch.NAMES_CLAUDE.search("Generated by [Claude Code]"))

    def test_a_booking_description_is_not_ready(self):
        self.assertTrue(branch.pull_request_faults(3199, "The store opens", "Before ready: x\n\nBooking."))

    def test_docs_alone_run_no_checks(self):
        self.assertEqual(core.code_paths(["STANDARDS.md", ".planning/a.md", "src/README.md"]), [])
        self.assertEqual(core.code_paths(["CLAUDE.md", "tools/lint.sh"]), ["tools/lint.sh"])


class CheckTests(unittest.TestCase):
    """3728 a repo's checks run by what changed, in order, and on the platform they need."""

    def setUp(self):
        self.ran = []
        self.saved = core.run, core.PLATFORM, core.git
        core.PLATFORM = "linux"
        core.run = lambda command, **_: self.ran.append(command[0]) or self.status.get(command[0], (0, ""))
        self.status = {}

    def tearDown(self):
        core.run, core.PLATFORM, core.git = self.saved

    def checks(self, *checks):
        report = core.Report()
        core.run_checks(report, ["src/app.py", "tools/build.sh"], list(checks))
        return report

    # 3728
    def test_a_check_runs_only_when_a_path_it_covers_changed(self):
        self.checks(core.Check("lint", ["ruff"], covers=("*.py",)), core.Check("web", ["npm"], covers=("web/*",)))
        self.assertEqual(self.ran, ["ruff"])

    # 3728 a check another machine runs is left, by name, and the branch is not ready
    def test_a_check_for_another_platform_is_left_for_it(self):
        report = self.checks(core.Check("build", ["xcodebuild"], needs="darwin"))
        self.assertEqual(self.ran, [])
        self.assertEqual(report.left, ["build"])
        self.assertEqual(core.verdict(report), 2)

    # 3728 a slow check waits until the cheap ones pass
    def test_a_waiting_check_starts_only_when_nothing_failed(self):
        self.status["ruff"] = (1, "E501 line too long")
        report = self.checks(core.Check("lint", ["ruff"]), core.Check("unit", ["pytest"], waits=True))
        self.assertEqual(self.ran, ["ruff"])
        self.assertEqual(report.failed, ["lint", "unit"])
        self.assertEqual(core.verdict(report), 1)

    # 3728
    def test_every_check_passing_is_ready(self):
        report = self.checks(core.Check("lint", ["ruff"]), core.Check("unit", ["pytest"], waits=True))
        self.assertEqual(self.ran, ["ruff", "pytest"])
        self.assertEqual(core.verdict(report), 0)

    # 3889 a basic run spares a simulator's check for the full one and is basic ready
    def test_a_basic_run_spares_the_simulator_s_checks(self):
        saved, core.BASIC = core.BASIC, True
        try:
            report = self.checks(core.Check("lint", ["ruff"]), core.Check("unit", ["xctest"], simulator=True))
            self.assertEqual(core.verdict(report), 0)
        finally:
            core.BASIC = saved
        self.assertEqual((self.ran, report.spared, report.left), (["ruff"], ["unit"], []))

    # 3889 the full run runs it, and a basic run still waits for a machine that can build
    def test_only_the_full_run_runs_a_simulator_s_check(self):
        self.checks(core.Check("unit", ["xctest"], simulator=True))
        self.assertEqual(self.ran, ["xctest"])
        saved, core.BASIC = core.BASIC, True
        try:
            report = self.checks(core.Check("build", ["xcodebuild"], needs="darwin"))
            self.assertEqual(core.verdict(report), 2)
        finally:
            core.BASIC = saved

    # 3728 a check that `on_paths` is handed only the changed files it covers
    def test_a_check_on_paths_gets_the_files_it_covers(self):
        given = []
        core.run = lambda command, **_: given.append(command) or (0, "")
        checks = [
            core.Check("format", ["ruff", "format", "--check"], covers=("*.py",), on_paths=True),
            core.Check("shell", ["shellcheck"], covers=("*.zsh",), on_paths=True),
        ]
        core.run_checks(core.Report(), ["tools/ready/ready.py", "tools/deleted-on-this-branch.py"], checks)
        self.assertEqual(given, [["ruff", "format", "--check", "tools/ready/ready.py"]])

    # 3728 a check that needs a program this machine lacks is left for one that has it
    def test_a_check_needing_a_missing_program_is_left(self):
        report = self.checks(core.Check("format", ["swiftformat"], needs="no-such-program-anywhere"))
        self.assertEqual((self.ran, report.left), ([], ["format"]))
        self.assertIsNone(core.missing("python3" if core.shutil.which("python3") else "sh"))
        self.assertIsNotNone(core.missing("darwin", platform="linux"))
        self.assertIsNone(core.missing("linux", platform="linux"))

    # 3728 a pinned tool runs from its own venv, first on PATH
    def test_a_pinned_tool_runs_from_its_venv(self):
        given = []
        saved = core.tool_path
        core.tool_path = lambda requirement: (f"/venv/{requirement}", "")
        core.run = lambda _command, env=None, **_: given.append(env["PATH"].split(os.pathsep)[0]) or (0, "")
        try:
            self.checks(core.Check("lint", ["ruff", "check", "."], tool="ruff==0.16.10"))
        finally:
            core.tool_path = saved
        self.assertEqual(given, ["/venv/ruff==0.16.10"])

    # 3728 without gh the pull request is read from the file `--request` names
    def test_the_pull_request_can_come_from_a_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
            # 3728 the GitHub API's answer says `open`, gh's `OPEN`
            file.write('{"number": 7, "title": "7 It opens", "body": "", "state": "open", "labels": ["cloud"]}')
        try:
            self.assertEqual(branch.pull_request(file.name)["number"], 7)
            report = core.Report()
            core.git = lambda *_: ""
            self.assertEqual(branch.check(report, "master", file.name)["number"], 7)
            self.assertNotIn("pull request", report.failed)
        finally:
            os.unlink(file.name)

    def test_4584_a_moved_repo_finds_its_pull_request_under_its_new_owner(self):
        asked = []

        def run(command, **_):
            asked.append(command[-1])
            if command[-1] == ".full_name":
                return 0, "nakedearth-maps/rikimaps\n"
            return 0, json.dumps([{"number": 7}])

        with (
            mock.patch.object(core, "run", run),
            mock.patch.object(branch.shutil, "which", lambda _: "/gh"),
            mock.patch.object(core, "git", lambda *_: "chore/x"),
        ):
            self.assertEqual(branch.pull_request()["number"], 7)
        self.assertTrue(asked[-1].endswith("head=nakedearth-maps:chore/x"), asked)


class ClaudeMdTests(unittest.TestCase):
    """4061 every CLAUDE.md is read whole by each agent, so it stays under 180 lines."""

    # 4061 179 lines pass, 180 fail, and a nested CLAUDE.md is held too
    def test_a_long_claude_md_fails(self):
        self.assertEqual(branch.claude_md_faults({"CLAUDE.md": 179}), [])
        faults = branch.claude_md_faults({"CLAUDE.md": 180, "Wasm/CLAUDE.md": 240, "docs/CLAUDE.md": 12})
        self.assertEqual([fault.split()[0] for fault in faults], ["CLAUDE.md", "Wasm/CLAUDE.md"])

    # 4061 the files git tracks are counted where they are
    def test_the_tracked_files_are_counted(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "Wasm"))
            for path, lines in (("CLAUDE.md", 3), ("Wasm/CLAUDE.md", 200)):
                with open(os.path.join(root, path), "w", encoding="utf-8") as file:
                    file.write("rule\n" * lines)
            with (
                mock.patch.object(core, "ROOT", root),
                mock.patch.object(core, "git", lambda *_: "CLAUDE.md\nWasm/CLAUDE.md"),
            ):
                self.assertEqual(branch.claude_md_sizes(), {"CLAUDE.md": 3, "Wasm/CLAUDE.md": 200})

    # 4061 this repo's own CLAUDE.md is within the limit
    def test_this_repo_s_claude_md_is_short_enough(self):
        self.assertEqual(branch.claude_md_faults(branch.claude_md_sizes()), [])


class MergeTests(unittest.TestCase):
    """4061 a branch that conflicts with the default branch names the files and how to fix it."""

    def setUp(self):
        self.saved = core.run, core.git
        core.git = lambda *_: ""

    def tearDown(self):
        core.run, core.git = self.saved

    def test_a_clean_merge_has_no_faults(self):
        core.run = lambda *_a, **_k: (0, "4b825dc\n")
        self.assertEqual(branch.merge_faults("master"), [])

    def test_a_conflict_names_its_files(self):
        core.run = lambda *_a, **_k: (1, "4b825dc\na.py\nb/c.swift\n\nAuto-merging a.py\nCONFLICT (content)\n")
        faults = branch.merge_faults("master")
        self.assertEqual(faults[0], "conflicts with origin/master in a.py, b/c.swift")
        self.assertIn("never rebase", faults[1])

    # 4061 git failing to merge at all stops the run too, with git's words
    def test_a_failing_merge_tree_is_a_fault(self):
        core.run = lambda *_a, **_k: (128, "fatal: not a valid object name origin/master\n")
        self.assertIn("fatal: not a valid object name", branch.merge_faults("master")[0])


class ImportedHistoryTests(unittest.TestCase):
    """53 commits a history merge brings in are not judged as the branch's own."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        self.saved = core.ROOT
        core.ROOT = self.root
        self.git("init", "-q", "-b", "master")
        self.commit("chore: 1 start")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        self.git("checkout", "-q", "-b", "plan/move")
        self.commit("chore: book ticket")

    def tearDown(self):
        core.ROOT = self.saved
        self.dir.cleanup()

    def git(self, *args, author=BY):
        name, email = author.rstrip(">").split(" <")
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
        }
        subprocess.run(["git", "-C", self.root, *args], check=True, env=env, capture_output=True)

    def commit(self, subject, author=BY):
        self.git("commit", "-q", "--allow-empty", "-m", subject, author=author)

    def merge_history(self, start):
        self.git("checkout", "-q", *start)
        self.commit("old words", author="Someone <a@b.c>")
        self.git("checkout", "-q", "plan/move")
        self.git("merge", "-q", "--no-ff", "--allow-unrelated-histories", "-m", "chore: 1 import", "other")

    def subjects(self):
        return [entry[0] for entry in branch.commits_on_branch("master")]

    def test_an_unrelated_history_is_left_out(self):
        self.merge_history(["--orphan", "other"])
        self.assertEqual(sorted(self.subjects()), ["chore: 1 import", "chore: book ticket"])
        self.assertEqual(branch.commit_faults(branch.commits_on_branch("master")), [])

    def test_a_branch_of_the_default_one_is_still_judged(self):
        self.merge_history(["-b", "other", "master"])
        self.assertIn("old words", self.subjects())
        self.assertEqual(len(branch.commit_faults(branch.commits_on_branch("master"))), 2)

    def test_a_commit_of_ones_own_after_the_import_is_judged(self):
        self.merge_history(["--orphan", "other"])
        self.commit("bad words")
        self.assertEqual(len(branch.commit_faults(branch.commits_on_branch("master"))), 1)


class MergeGuardTests(unittest.TestCase):
    """4066 a long check asks again whether the branch merges before it starts."""

    def setUp(self):
        self.ran = []
        self.saved = core.run, core.MERGE_GUARD
        core.run = lambda command, **_: self.ran.append(command[0]) or (0, "")

    def tearDown(self):
        core.run, core.MERGE_GUARD = self.saved

    def test_without_a_guard_it_merges(self):
        core.MERGE_GUARD = None
        self.assertTrue(core.still_merges(core.Report()))

    def test_a_conflict_starts_no_check_that_asks(self):
        asked = []
        core.MERGE_GUARD = lambda _report: asked.append(1) or False
        report = core.Report()
        with mock.patch("builtins.print"):
            core.run_checks(
                report,
                ["a.py"],
                [core.Check("quick", ["ruff"]), core.Check("release", ["xcodebuild"], merges_first=True)],
            )
        self.assertEqual((self.ran, asked, report.failed), (["ruff"], [1], ["release"]))

    def test_a_check_that_asks_runs_when_it_merges(self):
        core.MERGE_GUARD = lambda _report: True
        with mock.patch("builtins.print"):
            core.run_checks(core.Report(), ["a.py"], [core.Check("release", ["xcodebuild"], merges_first=True)])
        self.assertEqual(self.ran, ["xcodebuild"])

    # 4066 ready points the guard at the default branch it read
    def test_ready_sets_the_guard(self):
        with (
            mock.patch.object(branch, "default_branch", lambda: "main"),
            mock.patch.object(branch, "merge_faults", lambda base: [f"conflicts with origin/{base}"]),
            mock.patch.object(core, "free_bytes", lambda: 100 * GB),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(ready.main(["--lint"]), 1)
            report = core.Report()
            self.assertFalse(core.still_merges(report))
        self.assertEqual(report.failed, ["still merges into main"])


class DiskTests(unittest.TestCase):
    """4282 a full run on a Mac needs 15 GB free; any other run needs no minimum."""

    def test_a_full_run_on_a_mac_needs_15_gb(self):
        self.assertEqual(core.disk_faults(15 * GB, "darwin", basic=False, ci=False), [])
        faults = core.disk_faults(14.5 * GB, "darwin", basic=False, ci=False)
        self.assertEqual(faults[0], "14.5 GB free, a full run on a Mac needs 15 GB")

    def test_other_runs_need_no_minimum(self):
        for platform, basic, ci in (("darwin", True, False), ("darwin", False, True), ("linux", False, False)):
            with self.subTest(platform=platform, basic=basic, ci=ci):
                self.assertEqual(core.disk_faults(1 * GB, platform, basic=basic, ci=ci), [])

    def test_it_reads_the_flags_ready_set(self):
        with mock.patch.object(core, "PLATFORM", "darwin"), mock.patch.object(core, "BASIC", True):
            self.assertEqual(core.disk_faults(1 * GB, ci=False), [])
        with mock.patch.object(core, "PLATFORM", "darwin"), mock.patch.object(core, "BASIC", False):
            self.assertEqual(len(core.disk_faults(1 * GB, ci=False)), 2)

    # under 20 GB a full run on a Mac goes on, but tells the user to free disk
    def test_a_full_run_on_a_mac_warns_under_20_gb(self):
        for free, warned in ((14.9, False), (15, True), (19.9, True), (20, False), (200, False)):
            with self.subTest(free=free):
                warnings = core.disk_warnings(free * GB, "darwin", basic=False, ci=False)
                self.assertEqual(bool(warnings), warned)
        warning = core.disk_warnings(17.25 * GB, "darwin", basic=False, ci=False)[0]
        self.assertTrue(warning.startswith("17.2 GB free, under 20 GB: tell the user to free disk"))

    # a basic run, CI and Linux have less disk still, so neither the warning nor the stop applies
    def test_other_runs_are_not_warned(self):
        for platform, basic, ci in (("darwin", True, False), ("darwin", False, True), ("linux", False, False)):
            with self.subTest(platform=platform, basic=basic, ci=ci):
                self.assertEqual(core.disk_warnings(16 * GB, platform, basic=basic, ci=ci), [])
        with mock.patch.object(core, "PLATFORM", "darwin"), mock.patch.object(core, "BASIC", True):
            self.assertEqual(core.disk_warnings(16 * GB, ci=False), [])

    # ready warns once, at its first look at the disk, and runs on
    def test_ready_warns_once_and_goes_on(self):
        with (
            mock.patch.object(branch, "merge_faults", lambda _base: []),
            mock.patch.object(core, "free_bytes", lambda: 16 * GB),
            mock.patch.object(core, "PLATFORM", "darwin"),
            mock.patch.object(core, "BASIC", False),
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}),
            mock.patch("builtins.print"),
        ):
            report = core.Report()
            self.assertTrue(ready.merges(report, "master"))
            self.assertTrue(ready.merges(report, "master", "still "))
        self.assertEqual((report.warned, report.failed), (["free disk"], []))

    def test_free_bytes_reads_the_repo_s_disk(self):
        self.assertGreater(core.free_bytes(), 0)


class TimingTests(unittest.TestCase):
    """3614 a step says how long it took, stops at its limit, and the tests show as they run."""

    # 3614
    def test_a_span_reads_in_seconds_minutes_or_hours(self):
        self.assertEqual([core.took(s) for s in (42, 185, 3720)], ["42s", "3m 05s", "1h 02m"])

    # 3614 instant checks say no time; a step that took some says it
    def test_each_line_says_the_time_since_the_one_before(self):
        now = [0.0]
        report = core.Report(clock=lambda: now[0])
        self.assertEqual(report.spent(), "")
        now[0] = 125.0
        self.assertEqual(report.spent(), " (2m 05s)")
        self.assertEqual(report.total(), "2m 05s")

    # 3614 a step past its limit is stopped and fails, saying so
    def test_a_step_past_its_limit_stops_and_fails(self):
        status, output = core.run(["sleep", "30"], limit=1)
        self.assertEqual(status, 124)
        self.assertIn("stopped after 1s", output)

    # 3728 a tool this machine lacks fails its check instead of the script
    def test_a_missing_tool_fails_its_check(self):
        status, output = core.run(["no-such-tool-anywhere"])
        self.assertEqual(status, 127)
        self.assertIn("not installed", output)


class HintTests(unittest.TestCase):
    """127 gh printed a hint for agents beside its JSON, and a merge stopped on it."""

    def answer(self, script, name="gh"):
        with tempfile.TemporaryDirectory() as folder:
            tool = os.path.join(folder, name)
            with open(tool, "w") as file:
                file.write(f"#!/bin/sh\n{script}\n")
            os.chmod(tool, 0o700)
            with mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}):
                return core.run([name, "api", "repos/x"])

    # 127
    def test_a_hint_beside_gh_s_answer_is_not_part_of_it(self):
        self.assertEqual(self.answer("echo 'hint: wait' >&2; echo '{}'"), (0, "{}\n"))

    # 127 why gh failed is still said
    def test_gh_s_error_is_kept_when_it_fails(self):
        self.assertEqual(self.answer("echo '{}'; echo 'HTTP 404' >&2; exit 1"), (1, "{}\nHTTP 404\n"))

    # 127 a test's or a build's warnings stay in its log
    def test_other_tools_keep_their_warnings(self):
        self.assertEqual(self.answer("echo 'warning: w' >&2", name="some-tool"), (0, "warning: w\n"))


class LockTests(unittest.TestCase):
    """13 a file configs syncs is edited in configs, so ready fails one changed by hand."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name
        self.write("CLAUDE.md", b"rules\n")
        os.makedirs(os.path.join(self.root, "tools"))
        self.write("tools/ready.py", b"print()\n")
        files = {name: hashlib.sha256(data).hexdigest() for name, data in self.files.items()}
        self.write(branch.LOCK, json.dumps({"configs": "abc", "files": files}).encode())

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, data):
        self.files = {**getattr(self, "files", {}), name: data}
        with open(os.path.join(self.root, name), "wb") as file:
            file.write(data)

    # 13 the files as configs rendered them pass
    def test_13_files_as_rendered_pass(self):
        self.assertEqual(branch.lock_faults(self.root), [])

    # 13 a repo configs has not synced yet has no lock, and nothing is checked
    def test_13_no_lock_no_faults(self):
        os.unlink(os.path.join(self.root, branch.LOCK))
        self.assertEqual(branch.lock_faults(self.root), [])

    # 13 a hand edit names the file and where to edit it instead
    def test_13_a_hand_edit_fails(self):
        self.write("CLAUDE.md", b"rules, edited here\n")
        faults = branch.lock_faults(self.root)
        self.assertEqual(len(faults), 1)
        self.assertTrue(faults[0].startswith("CLAUDE.md differs from configs: edit it in configs"), faults)

    # 13 a synced file deleted by hand fails too
    def test_13_a_deleted_file_fails(self):
        os.unlink(os.path.join(self.root, "tools/ready.py"))
        self.assertEqual(
            branch.lock_faults(self.root),
            ["tools/ready.py is gone, yet configs syncs it: delete it in configs, not here"],
        )

    # 13 a lock that is not JSON, or lacks its files, is one fault, not a crash
    def test_13_a_broken_lock_fails_once(self):
        for broken in (b"{", b"{}", b"[]", b'{"files": 3}'):
            with self.subTest(broken=broken):
                self.write(branch.LOCK, broken)
                faults = branch.lock_faults(self.root)
                self.assertEqual(len(faults), 1)
                self.assertIn("is not configs' lock", faults[0])

    # 13 files the lock does not name are this repo's own and are left alone
    def test_13_unlocked_files_are_free(self):
        self.write("notes.md", b"mine\n")
        self.assertEqual(branch.lock_faults(self.root), [])


class SharedTests(unittest.TestCase):
    """3728 the shared files are the same in all thirteen repos."""

    # 47 the sync's lock, not a hash kept by hand in CLAUDE.md, holds every shared file
    def test_the_lock_holds_the_shared_files(self):
        with open(os.path.join(core.ROOT, "CLAUDE.md")) as file:
            self.assertIsNone(re.search(r"sha256 `[0-9a-f]{64}`", file.read()), "the lock replaced it")
        path = os.path.join(core.ROOT, branch.LOCK)
        if not os.path.isfile(path):
            return  # configs, the source, keeps no lock of its own
        with open(path) as file:
            locked = json.load(file)["files"]
        for shared in shared_files():
            self.assertIn(os.path.relpath(shared, core.ROOT).replace(os.sep, "/"), locked)
        self.assertEqual(branch.lock_faults(core.ROOT), [])

    # 3843 the shared files are the core, the parts and these tests; a repo's own go in custom/
    def test_the_shared_files_are_these(self):
        names = [os.path.relpath(path, HERE) for path in shared_files()]
        expected = [
            "WORKFLOW.md",
            "belongs.py",
            "branch.py",
            "build.py",
            "core.py",
            "lint.py",
            "others.py",
            "pipeline.py",
            "ready.py",
            "repository.py",
            "runs.py",
            "states.py",
            "test/test_ready.py",
            "unit.py",
            "versions.py",
        ]
        self.assertEqual(names, expected)

    # 3728 every repo carries its own checks beside the shared ones
    def test_this_repo_has_its_checks(self):
        custom = core.load_custom()
        hooks = [part for part in core.PARTS if callable(getattr(custom, part, None))]
        if hooks:
            self.assertEqual(sorted(getattr(custom, "NAMES", {})), sorted(hooks), "NAMES says what each part runs")
            return
        names = [check.name for check in custom.CHECKS]
        self.assertTrue(names)
        self.assertEqual(sorted(names), sorted(set(names)), "two checks share a name, and so a log")
        self.assertEqual([c for c in custom.CHECKS if not isinstance(c, core.Check)], [])
        self.assertEqual([c.name for c in custom.CHECKS if c.part not in core.PARTS], [])


def shared_files():
    found = []
    for folder, folders, files in os.walk(HERE):
        folders[:] = sorted(name for name in folders if name not in ("custom", "__pycache__"))
        # 3971 the workflow the shared rules lean on is held to the hash with the code
        found += [os.path.join(folder, name) for name in sorted(files) if name.endswith((".py", ".md"))]
    return sorted(found, key=lambda path: os.path.relpath(path, HERE))


class PartTests(unittest.TestCase):
    """3843 each part of the checks runs alone by its flag, and alone it never says Ready."""

    def test_no_flag_is_every_part(self):
        args = ready.parse([])
        self.assertTrue(args.whole)
        self.assertEqual(args.parts, ["lint", "build", "unit"])

    def test_flags_pick_their_parts_in_order(self):
        args = ready.parse(["--unit", "--lint"])
        self.assertFalse(args.whole)
        self.assertEqual(args.parts, ["lint", "unit"])
        self.assertEqual(ready.parse(["--branch"]).parts, [])

    def test_mark_needs_every_part(self):
        with self.assertRaises(SystemExit):
            ready.parse(["--lint", "--mark"])

    def test_a_part_runs_its_own_checks_only(self):
        ran = []

        class Custom:
            CHECKS = (core.Check("ruff", ["ruff"]), core.Check("pytest", ["pytest"], part="unit"))

        saved = core.run
        core.run = lambda command, **_: ran.append(command[0]) or (0, "")
        try:
            core.run_part(core.Report(), ["a.py"], Custom, "unit")
        finally:
            core.run = saved
        self.assertEqual(ran, ["pytest"])

    def test_a_repo_function_named_for_the_part_runs_instead(self):
        called = []

        class Custom:
            CHECKS = (core.Check("ruff", ["ruff"]),)

            @staticmethod
            def lint(_report, paths):
                called.append(paths)

        core.run_part(core.Report(), ["a.py"], Custom, "lint")
        self.assertEqual(called, [["a.py"]])

    # 3889 basic is every part, so it can mark; with a part flag it is refused
    def test_basic_is_every_part(self):
        args = ready.parse(["--basic", "--mark"])
        self.assertTrue(args.whole and args.basic and args.mark)
        with self.assertRaises(SystemExit):
            ready.parse(["--basic", "--lint"])

    # 4111 docs is the whole run for Markdown alone, so it can mark; with basic or a part it is refused
    def test_docs_is_every_part(self):
        args = ready.parse(["--docs", "--mark"])
        self.assertTrue(args.whole and args.docs and args.mark)
        for other in ("--basic", "--lint", "--branch", "--paint"):
            with self.subTest(other), self.assertRaises(SystemExit):
                ready.parse(["--docs", other])

    # 4111 a docs run fails on any file not a doc, and passes on docs alone with nothing run
    def test_docs_fail_on_a_file_not_a_doc(self):
        report = core.Report()
        ready.check_parts(report, core.PARTS, ["CLAUDE.md", "tools/lint.sh"], ["tools/lint.sh"], None, docs=True)
        self.assertEqual(report.failed, ["docs alone"])
        report = core.Report()
        ready.check_parts(report, core.PARTS, ["CLAUDE.md"], [], None, docs=True)
        self.assertEqual(report.failed, [])

    def test_some_parts_alone_are_never_ready(self):
        args = ready.parse(["--lint"])
        self.assertEqual(ready.part_verdict(core.Report(), args), 0)
        report = core.Report()
        report.fail("ruff", [])
        self.assertEqual(ready.part_verdict(report, args), 1)

    def test_the_listing_names_each_part(self):
        class Custom:
            CHECKS = (
                core.Check("ruff", ["ruff"], covers=("*.py",)),
                core.Check("npm", ["npm"], covers=("web/*",), part="unit"),
            )

        lines = ready.listing(["a.py"], Custom)
        self.assertEqual(lines[0], "lint: ruff")
        self.assertEqual(lines[2], "unit: nothing these changes reach")
        self.assertEqual(ready.listing(["tools/ready/core.py"], Custom)[0], "lint: ready's tests, ruff")


class MarkTests(unittest.TestCase):
    """3889 marking makes a draft ready and labels it with the run that passed."""

    def setUp(self):
        self.asked = []
        self.failing = set()
        self.finished = []
        self.saved = core.run, ready.shutil.which, states.finish
        core.run = lambda command, **_: self.asked.append(command[1:3]) or (int(command[2] in self.failing), "")
        ready.shutil.which = lambda _name: "/usr/bin/gh"
        states.finish = lambda number, label: self.finished.append((number, label)) or 0

    def tearDown(self):
        core.run, ready.shutil.which, states.finish = self.saved

    # 3889
    def test_a_draft_is_marked_ready_then_labelled(self):
        self.assertEqual(ready.mark({"number": 7, "isDraft": True}, "done-basic"), 0)
        self.assertEqual((self.asked, self.finished), ([["pr", "ready"]], [("7", "done-basic")]))

    # 3889 a PR the basic run marked is only labelled `done-full` by the full one
    def test_a_ready_pull_request_is_only_labelled(self):
        self.assertEqual(ready.mark({"number": 7, "draft": False}, "done-full"), 0)
        self.assertEqual((self.asked, self.finished), ([], [("7", "done-full")]))

    # 3955 a cloud session's gh cannot `gh pr ready`, so its proxy's REST marks it
    def test_a_cloud_session_marks_ready_over_rest(self):
        self.failing = {"ready"}
        # 3968 a cloud session, not a workflow, whichever runs the test
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "", "CLAUDE_CODE_REMOTE": "true"}):
            self.assertEqual(ready.mark({"number": 7, "draft": True}, "done-basic"), 0)
        self.assertEqual(self.asked, [["pr", "ready"], ["api", "-X"]])
        self.assertEqual(self.finished, [("7", "done-basic")])

    # 3889 without gh both are left to do by hand, by name
    def test_without_gh_it_is_left_by_hand(self):
        ready.shutil.which = lambda _name: None
        self.assertEqual(ready.mark({"number": 7, "isDraft": True}, "done-basic"), 0)
        self.assertEqual((self.asked, self.finished), ([], []))


UNBLOCKING = {
    "number": 4193,
    "state": "open",
    "draft": False,
    "mergeable": True,
    "labels": [{"name": "mac"}, {"name": "done-full"}],
}


class OthersTests(unittest.TestCase):
    """4217 the open PRs of the thirteen repos and configs, and a PR that unblocks them merged by an agent."""

    def setUp(self):
        self.asked = []
        self.answers = {}
        self.saved = core.run, others.shutil.which
        others.shutil.which = lambda _name: "/usr/bin/gh"

        def run(command, **_):
            self.asked.append(command[2:])
            path = next((part for part in command[2:] if part.startswith("repos/")), "")
            return 0, json.dumps(self.answers.get(path, {}))

        core.run = run

    def tearDown(self):
        core.run, others.shutil.which = self.saved

    # 13 configs follows the thirteen, and the repos go by the names they carry now; 96
    def test_13_the_thirteen_repos_and_configs_are_listed(self):
        self.assertEqual(len(others.REPOS), 14)
        self.assertIn("configs", others.REPOS)
        self.assertIn("app-core", others.REPOS)
        self.assertIn("mapsons", others.REPOS)
        self.assertEqual(others.short(others.REPOS[1]), "maptiles")
        self.assertEqual(others.short("someone/" + others.REPOS[1]), "maptiles")
        self.assertEqual(others.short("nakedearth-maps/app-rikimaps"), "rikimaps")
        self.assertEqual(others.short("icons"), "mapicons")
        # 96 the NakedEarth repos go by the short names configs' repos.yml gives them
        for name in ("ui", "ios", "android"):
            self.assertIn(f"app-{name}", others.REPOS)
            self.assertEqual(others.short(f"nakedearth-maps/app-{name}"), name)
            self.assertEqual(others.current(f"app-{name}"), f"app-{name}")

    # 13 a checkout cloned before the rename names its repo the old way, and still finds it
    def test_13_a_former_name_is_the_repo_s_current_one(self):
        self.assertEqual(others.current("skifahrer/rikimaps"), "app-rikimaps")
        self.assertEqual(others.current("maps-core"), "app-core")
        self.assertEqual(others.current("nakedearth-maps/configs"), "configs")
        self.assertEqual(others.short("skifahrer/mapicons"), "mapicons")

    def test_4584_the_repos_name_no_owner(self):
        # 4584 rikimaps and maps-core moved owner, and --others kept reading the old ones
        self.assertFalse([repo for repo in others.REPOS if "/" in repo])

    # 13 the owners are looked up by the current names, an old-named checkout's too
    def test_4584_each_owner_is_found_where_the_repo_is_now(self):
        reachable = "nakedearth-maps/app-rikimaps\nnakedearth-maps/app-core\nskifahrer/ferrostar"

        def run(command, **_):
            path = next((part for part in command[2:] if part.startswith(("repos/", "user/"))), "")
            if path.startswith("user/repos"):
                return 0, reachable
            if path == "repos/skifahrer/icons":
                return 0, json.dumps({"full_name": "nakedearth-maps/icons"})
            return 1, ""

        core.run = run
        found = others.owners("skifahrer/rikimaps")
        self.assertEqual(found["app-rikimaps"], "skifahrer/rikimaps", "this checkout's own is kept")
        self.assertEqual(found["app-core"], "nakedearth-maps/app-core")
        self.assertEqual(found["ferrostar"], "skifahrer/ferrostar")
        self.assertEqual(found["icons"], "nakedearth-maps/icons", "a moved repo is followed")
        self.assertIsNone(found["schemas"], "a repo found nowhere is said to be unreadable")
        self.assertNotIn("rikimaps", found)

    def test_a_line_shows_the_state_the_marks_and_the_overlap(self):
        pull = {"number": 7, "title": "It opens", "draft": True, "labels": [{"name": "mac"}, {"name": "coding"}]}
        self.assertEqual(others.line(pull, 2), "  #7 [draft, coding, 2 of your files] It opens")
        self.assertEqual(others.line({"number": 8, "title": "x", "labels": []}), "  #8 [no state] x")

    def test_only_a_ready_done_full_mergeable_pr_with_a_reason_may_be_merged(self):
        self.assertEqual(others.unblocking_faults(UNBLOCKING, "it fixes the tests #4190 waits on"), [])
        for change, why in (
            ({"draft": True}, "a draft"),
            ({"labels": [{"name": "done-basic"}]}, "not `done-full`"),
            ({"mergeable": None}, "mergeable"),
            ({"state": "closed"}, "not open"),
        ):
            with self.subTest(why):
                faults = others.unblocking_faults({**UNBLOCKING, **change}, "it fixes the tests")
                self.assertEqual(len(faults), 1)
                self.assertIn(why, faults[0])
        self.assertEqual(len(others.unblocking_faults(UNBLOCKING, " ")), 1)

    def test_a_merge_is_commented_with_its_reason(self):
        self.answers["repos/{owner}/{repo}/pulls/4193"] = UNBLOCKING
        self.assertEqual(others.merge_unblocking(4193, "it fixes the tests three runners wait on."), 0)
        self.assertEqual(self.asked[1][:3], ["-X", "PUT", "repos/{owner}/{repo}/pulls/4193/merge"])
        comment = self.asked[2]
        self.assertEqual(comment[0], "repos/{owner}/{repo}/issues/4193/comments")
        self.assertIn("Merged automatically because it fixes the tests three runners wait on.", comment[2])

    def test_a_refused_merge_merges_and_comments_nothing(self):
        self.answers["repos/{owner}/{repo}/pulls/4193"] = {**UNBLOCKING, "draft": True}
        self.assertEqual(others.merge_unblocking(4193, "it fixes the tests"), 1)
        self.assertEqual(len(self.asked), 1)

    def test_the_flags_run_alone(self):
        self.assertTrue(ready.parse(["--others"]).labelling)
        self.assertEqual(ready.parse(["--merge-unblocking", "4193", "--because", "x"]).merge_unblocking, 4193)
        for wrong in (["--others", "--mark"], ["--because", "x"], ["--others", "--lint"]):
            with self.subTest(wrong), self.assertRaises(SystemExit):
                ready.parse(wrong)


class PipelineTests(unittest.TestCase):
    """4013 a workflow/ or action/ branch is checked by its pipeline's validation alone."""

    def setUp(self):
        self.ran = []
        self.saved = core.run, core.tool_path, core.git
        core.run = lambda command, **_: self.ran.append(command[0]) or (0, "")
        core.tool_path = lambda _requirement: ("/venv", "")
        exists = mock.patch.object(core.os.path, "exists", return_value=True)
        exists.start()
        self.addCleanup(exists.stop)

    def tearDown(self):
        core.run, core.tool_path, core.git = self.saved

    def test_workflow_and_action_are_branch_kinds(self):
        for name in ("workflow/nightly-at-two", "action/cache-key"):
            with self.subTest(name):
                self.assertIsNone(branch.branch_fault(name))
                self.assertTrue(pipeline.is_pipeline(name))
        self.assertFalse(pipeline.is_pipeline("feature/workflow-editor"))

    def test_each_pipeline_file_reaches_its_validation(self):
        report = core.Report()
        changed = [".github/workflows/ci.yml", ".github/actions/cache/action.yml", ".github/scripts/plan.py"]
        pipeline.check(report, changed)
        self.assertEqual(self.ran, ["actionlint", "check-jsonschema", "python3"])
        self.assertEqual(report.failed, [])

    def test_a_pipeline_branch_holds_nothing_else(self):
        report = core.Report()
        pipeline.check(report, [".github/workflows/ci.yml", "src/app.py"])
        self.assertEqual(report.failed, ["pipeline only"])
        self.assertEqual(
            pipeline.outside(["react-native/.github/actions/setup/action.yml", "tools/x.py"]), ["tools/x.py"]
        )

    def test_ready_runs_the_pipeline_in_place_of_the_parts(self):
        ran_parts = []
        saved = (branch.check, branch.default_branch, branch.changed_paths, core.load_custom, ready.PARTS)
        branch.check = lambda *_: None
        branch.default_branch = lambda: "master"
        branch.changed_paths = lambda _base: [".github/workflows/ci.yml"]
        core.load_custom = lambda: None
        core.git = lambda *arguments: "workflow/nightly" if arguments[0] == "branch" else ""
        ready.PARTS = {part: mock.Mock(check=lambda *_, part=part: ran_parts.append(part)) for part in core.PARTS}
        merging = mock.patch.object(branch, "merge_faults", lambda _base: [])
        merging.start()
        roomy = mock.patch.object(core, "free_bytes", lambda: 100 * GB)
        roomy.start()
        self.addCleanup(roomy.stop)
        try:
            self.assertEqual(ready.main([]), 0)
            listed = ready.listing([".github/workflows/ci.yml"], None, "workflow/nightly")
        finally:
            branch.check, branch.default_branch, branch.changed_paths, core.load_custom, ready.PARTS = saved
            merging.stop()
        self.assertEqual((ran_parts, self.ran), ([], ["actionlint"]))
        self.assertEqual(listed, ["pipeline: workflows"])


class StateTests(unittest.TestCase):
    """3955 a pull request is in one state, its label in a palette from red to green."""

    def setUp(self):
        self.asked = []
        self.labels = []
        self.saved = core.run, states.shutil.which
        states.shutil.which = lambda _name: "/usr/bin/gh"

        self.draft = "true"
        self.undone = 0

        def run(command, **_):
            self.asked.append(command[2:])
            if command[1:3] == ["pr", "ready"]:
                return self.undone, ""
            if command[2:3] == ["repos/{owner}/{repo}/pulls/7"]:
                return 0, self.draft
            listing = command[2:3] == ["repos/{owner}/{repo}/issues/7/labels"] and "--jq" in command
            return 0, "\n".join(self.labels) if listing else ""

        core.run = run

    def tearDown(self):
        core.run, states.shutil.which = self.saved

    def deleted(self):
        return [asked[2].rsplit("/", 1)[-1] for asked in self.asked if asked[:2] == ["-X", "DELETE"]]

    # 3955 red first, green last; 3980 every state its own colour, and none passes for done
    # 4055 a traffic light: no purple or blue, the hue only climbs from red towards green
    def test_the_palette_runs_from_red_to_green(self):
        def hue(name):
            red, green, blue = (int(states.colour(name)[at : at + 2], 16) / 255 for at in (0, 2, 4))
            return colorsys.rgb_to_hls(red, green, blue)[0] * 360

        self.assertEqual(states.LABELS[0][0], "blocked")
        self.assertEqual(states.LABELS[-1][0], "done-full")
        self.assertAlmostEqual(hue("blocked"), 0, delta=1)
        self.assertEqual(len(states.HUES), len(states.NAMES))
        for name in states.NAMES:
            with self.subTest(name):
                self.assertFalse(90 <= hue(name) <= 160, "a state as green as done")
        for name in ("done-basic", "done-full"):
            self.assertAlmostEqual(hue(name), 122, delta=5)
        self.assertEqual(len({states.colour(name) for name, _ in states.LABELS}), len(states.LABELS))
        steps = [hue(name) for name in states.NAMES]
        self.assertEqual(steps, sorted(set(steps)), "the states step from red towards green in order")
        self.assertLess(steps[-1], 90, "a state past yellow-green, towards blue")

    # 3968 where a PR was booked has a colour of its own: cloud light blue, a Mac near white
    def test_the_places_have_their_colours(self):
        self.assertEqual(states.colour("cloud"), "a5d8ff")
        self.assertEqual(states.colour("mac"), states.colour("local"))
        self.assertEqual(states.colour("workflow"), "d0d7de")
        self.assertEqual({name for name, _ in states.PLACES}, {"cloud", "mac", "local", "workflow"})

    # 3968 painting renames `basic` and `full`, so the PRs that carry them keep them
    def test_an_old_mark_is_renamed(self):
        core.run = lambda command, **_: (
            self.asked.append(command[2:]) or (int(command[4:5] == ["repos/{owner}/{repo}/labels/done-full"]), "")
        )
        self.assertEqual(states.paint("done-full"), 0)
        renamed = self.asked[-1]
        self.assertEqual(renamed[:3], ["-X", "PATCH", "repos/{owner}/{repo}/labels/full"])
        self.assertIn("new_name=done-full", renamed)

    # 3968 painting reaches every state, mark and place; 4055 and `take me`
    def test_painting_reaches_every_label(self):
        states.paint_all()
        painted = {asked[2].rsplit("/", 1)[-1] for asked in self.asked}
        self.assertEqual(len(painted), len(states.EVERY))
        self.assertIn("workflow", painted)
        self.assertIn("take%20me", painted)

    # 4055 `take me` is a flag beside the state, in a colour no state or place has
    def test_take_me_is_a_flag_of_its_own_colour(self):
        self.assertNotIn(states.TAKE_ME, states.NAMES)
        others = {states.colour(name) for name, _ in states.LABELS + states.PLACES}
        self.assertNotIn(states.colour(states.TAKE_ME), others)

    # 4055 the continuation is its paragraph, up to the next blank line
    def test_the_continuation_is_read_from_the_description(self):
        body = "Before ready: x\n\nDoes y.\n\nContinuation: half done\n- next: tests\n\n@skifahrer"
        self.assertEqual(states.continuation(body), "Continuation: half done\n- next: tests")
        last = "Continuation: at the end\n- left: all"
        self.assertEqual(states.continuation(last), last)
        self.assertIsNone(states.continuation("Before ready: x\n\n@skifahrer"))
        self.assertIsNone(states.continuation(None))

    # 4055 no hand-over without a continuation, so a taker always finds one
    def test_a_hand_over_needs_a_continuation(self):
        self.assertEqual(states.hand_over(7, "Before ready: x\n\n@skifahrer"), 1)
        self.assertEqual(self.asked, [])
        self.assertEqual(states.hand_over(7, "Continuation: left the tests"), 0)
        self.assertIn(["repos/{owner}/{repo}/issues/7/labels", "-f", "labels[]=take me"], self.asked)

    # 4055 taking over takes `take me` off and shows the continuation
    def test_a_take_over_takes_the_flag_off(self):
        self.labels = ["cloud", "coding", "take me"]
        with mock.patch("builtins.print") as shown:
            self.assertEqual(states.take_over(7, "Continuation: left the tests"), 0)
        shown.assert_called_with("Continuation: left the tests")
        self.assertEqual(self.deleted(), ["take%20me"])
        self.asked, self.labels = [], ["cloud"]
        with mock.patch("builtins.print"):
            states.take_over(7, "")
        self.assertEqual(self.deleted(), [])

    # 3955 the states the rules name, every one with a label
    def test_every_state_is_named(self):
        named = {"booked", "investigating", "coding", "coded", "testing", "benchmarking", "ready", "ready running"}
        named |= {"bug fixing", "waiting for mac", "waiting for ci", "blocked"}
        self.assertEqual(set(states.NAMES), named)
        self.assertNotIn("cloud", states.NAMES)
        self.assertNotIn("mac", states.NAMES)

    # 3955 moving takes the state before off and leaves cloud, mac and the marks
    def test_a_move_takes_the_state_before_off(self):
        self.labels = ["cloud", "ready running", "testing", "done-basic"]
        self.assertEqual(states.move(7, "waiting for ci"), 0)
        self.assertIn(["repos/{owner}/{repo}/issues/7/labels", "-f", "labels[]=waiting for ci"], self.asked)
        self.assertEqual(self.deleted(), ["ready%20running", "testing"])

    # coding or fixing again takes the marks off a done PR, so it reads as not done
    def test_working_again_takes_the_marks_off(self):
        for state in states.WORKING:
            with self.subTest(state=state):
                self.asked = []
                self.labels = ["cloud", "ready", "done-basic", "done-full", "take me"]
                self.assertEqual(states.move(7, state), 0)
                self.assertEqual(self.deleted(), ["ready", "done-basic", "done-full"])

    # a PR worked on again is a draft again, so it cannot be merged half done
    def test_working_again_makes_a_ready_pr_a_draft(self):
        self.labels, self.draft = ["mac", "done-full"], "false"
        self.assertEqual(states.move(7, "bug fixing"), 0)
        self.assertIn(["ready", "--undo", "7"], self.asked)
        self.assertNotIn("repos/{owner}/{repo}/pulls/7/ccr/convert_to_draft", [a[2] for a in self.asked if len(a) > 2])

    # a cloud session's gh has no GraphQL, so its proxy's endpoint makes the draft
    def test_without_graphql_the_draft_is_made_through_the_proxy(self):
        self.labels, self.draft, self.undone = ["cloud", "done-basic"], "false", 1
        self.assertEqual(states.move(7, "coding"), 0)
        self.assertIn(["-X", "POST", "repos/{owner}/{repo}/pulls/7/ccr/convert_to_draft"], self.asked)

    def test_a_draft_stays_as_it_is(self):
        self.labels = ["cloud", "booked"]
        self.assertEqual(states.move(7, "coding"), 0)
        self.assertNotIn(["ready", "--undo", "7"], self.asked)
        self.assertNotIn(["-X", "POST", "repos/{owner}/{repo}/pulls/7/ccr/convert_to_draft"], self.asked)

    # a draft that could not be made is a failed move
    def test_a_draft_that_fails_fails_the_move(self):
        self.labels, self.draft, self.undone = ["cloud"], "false", 1
        saved = core.run

        def refused(command, **kwargs):
            return (1, "") if "convert_to_draft" in " ".join(command) else saved(command, **kwargs)

        core.run = refused
        self.assertEqual(states.move(7, "coding"), 1)

    # waiting, testing and the runs leave a done PR done and ready to merge
    def test_other_states_leave_the_marks_and_the_draft(self):
        for state in set(states.NAMES) - set(states.WORKING):
            with self.subTest(state=state):
                self.asked, self.labels, self.draft = [], ["done-full"], "false"
                states.move(7, state)
                self.assertEqual(self.deleted(), [])
                self.assertNotIn(["ready", "--undo", "7"], self.asked)

    # without gh the unmarking is asked for by hand
    def test_without_gh_working_again_is_said(self):
        states.shutil.which = lambda _name: None
        with mock.patch("builtins.print") as said:
            self.assertEqual(states.move(7, "coding"), 0)
        self.assertIn("make it a draft", said.call_args[0][0])
        self.assertEqual(self.asked, [])

    # 3955 a state with a space is a path of its own
    def test_a_state_with_a_space_is_quoted(self):
        self.labels = ["ready running"]
        states.move(7, "waiting for mac")
        self.assertEqual(self.deleted(), ["ready%20running"])
        self.assertIn("repos/{owner}/{repo}/labels/waiting%20for%20mac", [asked[2] for asked in self.asked])

    # 3955 a label the repo lacks is made in its colour
    def test_a_missing_label_is_made_in_its_colour(self):
        core.run = lambda command, **_: self.asked.append(command[2:]) or (int("PATCH" in command), "")
        states.paint("coded")
        made = self.asked[-1]
        self.assertEqual(made[:3], ["repos/{owner}/{repo}/labels", "-f", "name=coded"])
        self.assertIn(f"color={states.colour('coded')}", made)

    # 3976 clearing takes every state off and nothing else
    def test_clearing_takes_only_the_states_off(self):
        self.labels = ["mac", "ready", "done-full"]
        self.assertEqual(states.clear(7), 0)
        self.assertEqual(self.deleted(), ["ready"])
        self.assertTrue(states.marked(["done-basic"]))
        self.assertFalse(states.marked(["cloud", "ready"]))

    # 3955 marking leaves no state on
    def test_finishing_takes_every_state_off(self):
        self.labels = ["mac", "ready running", "done-basic"]
        self.assertEqual(states.finish(7, "done-full"), 0)
        self.assertEqual(self.deleted(), ["ready%20running"])

    # 4055 a marked PR is done, so it is no longer for taking
    def test_finishing_takes_take_me_off(self):
        self.labels = ["cloud", "coding", "take me"]
        states.finish(7, "done-basic")
        self.assertEqual(self.deleted(), ["coding", "take%20me"])

    def test_an_unknown_state_is_refused(self):
        with self.assertRaises(ValueError):
            states.move(7, "done")

    # 3955 without gh it is said, not done
    def test_without_gh_the_move_is_left_by_hand(self):
        states.shutil.which = lambda _name: None
        self.assertEqual(states.move(7, "coding"), 0)
        self.assertEqual(self.asked, [])

    # 3955 two states at once are named, and stop nothing
    def test_two_states_at_once_are_a_warning(self):
        self.assertEqual(states.state_warnings(["cloud", "coding"]), [])
        self.assertEqual(len(states.state_warnings(["coding", "testing"])), 1)
        # 3976 a Mac's PR waiting for a Mac is named
        self.assertEqual(len(states.state_warnings(["mac", "waiting for mac"], "mac")), 1)
        self.assertEqual(states.state_warnings(["cloud", "waiting for mac"], "cloud"), [])
        # 4055 a PR still for taking is named
        self.assertEqual(len(states.state_warnings(["cloud", "coding", "take me"], "cloud")), 1)


class NumberTests(unittest.TestCase):
    """4275 each check is numbered in the order it came; a warning is no check."""

    def test_4275_every_verdict_takes_the_next_number(self):
        report = core.Report()
        with mock.patch("sys.stdout", new_callable=io.StringIO) as shown:
            report.passed("branch", "lint/x")
            report.warn("pull request's words", "no Session line")
            report.fail("commits", ["a fault"])
            report.leave("unit tests", "on a Mac")
            report.spare("release build")
            report.judge("CLAUDE.md size", [])
        lines = [line for line in shown.getvalue().splitlines() if not line.startswith("    ")]
        self.assertEqual(
            lines,
            [
                "✔ 1. branch: lint/x",
                "! pull request's words: no Session line",
                "✘ 2. commits",
                "… 3. unit tests: on a Mac",
                "· 4. release build: the full ready runs it",
                "✔ 5. CLAUDE.md size",
            ],
        )


class ResumeTests(unittest.TestCase):
    """4275 a broken run is resumed: the checks it passed are skipped, the rest run."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.object(core, "PROGRESS", os.path.join(self.folder.name, "ready", "progress.json"))
        patch.start()
        self.addCleanup(patch.stop)
        self.out = mock.patch("sys.stdout", new_callable=io.StringIO)
        self.shown = self.out.start()
        self.addCleanup(self.out.stop)

    def kept(self):
        with open(core.PROGRESS) as file:
            return json.load(file)

    def test_4275_without_resume_nothing_is_skipped(self):
        report = core.Report()
        self.assertFalse(report.done("lint"))
        self.assertEqual((report.number, report.passes), (0, []))

    def test_4275_a_resumed_check_is_numbered_and_named_skipped(self):
        report = core.Report(resumed=["lint"])
        report.passed("branch")
        self.assertTrue(report.done("lint"))
        self.assertFalse(report.done("unit tests"))
        self.assertIn("✔ 2. lint: passed in the run resumed, skipped", self.shown.getvalue())
        self.assertEqual((report.passes, report.skipped), (["branch", "lint"], ["lint"]))

    def test_4275_each_pass_is_kept_as_it_comes(self):
        report = core.Report(keep=core.progress_of("abc", ["--basic"]))
        report.passed("branch")
        self.assertEqual(self.kept(), {"head": "abc", "flags": ["--basic"], "passed": ["branch"]})
        report.fail("lint", ["x"])
        report.passed("build")
        self.assertEqual(self.kept()["passed"], ["branch", "build"])

    def test_4275_a_resumed_run_that_breaks_again_keeps_what_it_did_not_reach(self):
        report = core.Report(resumed=["lint", "build", "unit tests"], keep=core.progress_of("abc", []))
        report.done("lint")
        report.fail("build", ["broke"])
        self.assertEqual(self.kept()["passed"], ["lint", "unit tests"])

    def test_4275_what_a_run_resumes(self):
        cases = [
            ("no file", None, "abc", ([], "no run before")),
            ("not json", "{", "abc", ([], "no run before")),
            ("not a record", "[1]", "abc", ([], "no run before")),
            ("no list", '{"passed": "lint"}', "abc", ([], "no run before")),
            ("other flags", '{"head": "abc", "flags": ["--basic"], "passed": ["lint"]}', "abc", ([], "other flags")),
            ("same commit", '{"head": "abc", "flags": [], "passed": ["lint"]}', "abc", (["lint"], "")),
            ("empty", '{"head": "abc", "flags": [], "passed": []}', "abc", ([], "")),
        ]
        for name, text, head, (passed, why) in cases:
            with self.subTest(name):
                if os.path.exists(core.PROGRESS):
                    os.remove(core.PROGRESS)
                if text is not None:
                    os.makedirs(os.path.dirname(core.PROGRESS), exist_ok=True)
                    with open(core.PROGRESS, "w") as file:
                        file.write(text)
                got, before, moved, said = core.resumable(head, [])
                self.assertEqual((got, before, moved), (passed, [], []))
                if why:
                    self.assertIn(why, said)
                else:
                    self.assertEqual(said, "")

    def on_another_commit(self, changed, status=0, head="abc1234"):
        """What a run resumes once `changed` differs from the commit its `lint` and builds passed on."""
        os.makedirs(os.path.dirname(core.PROGRESS), exist_ok=True)
        with open(core.PROGRESS, "w") as file:
            json.dump({"head": head, "flags": [], "passed": ["debug build", "docs tool", "lint"]}, file)
        with mock.patch.object(core, "run", lambda *_a, **_kw: (status, "".join(f"{path}\0" for path in changed))):
            return core.resumable("def5678", [])

    # 172 app-ios #66: its unit tests ran on the build from before the fix they were to prove
    def test_172_a_build_runs_again_once_a_file_it_covers_changed(self):
        resumed, before, moved, why = self.on_another_commit(["AppTests/BenchTests.swift"])
        self.assertIn("abc1234", why)
        built = ("App/*", "AppTests/*")
        checks = [
            core.Check("debug build", ["build"], covers=built, part="build"),
            core.Check("unit tests", ["unit"], covers=built, part="unit"),
            core.Check("docs tool", ["docs"], covers=("tools/*",)),
        ]
        ran = []
        with mock.patch.object(core, "run", lambda command, **_kw: ran.append(command[0]) or (0, "")):
            report = core.Report(resumed=resumed, passed_before=before, moved=moved)
            core.run_checks(report, ["AppTests/BenchTests.swift", "tools/a.py"], checks)
        self.assertEqual((ran, report.skipped), (["build", "unit"], ["docs tool"]))

    def test_172_a_check_that_does_not_say_what_it_covers_runs_again(self):
        resumed, before, moved, _ = self.on_another_commit(["a.swift"])
        report = core.Report(resumed=resumed, passed_before=before, moved=moved)
        self.assertFalse(report.done("lint"))
        self.assertFalse(report.done("lint", core.Check("lint", ["lint"])))
        self.assertFalse(report.done("never passed", core.Check("never passed", ["x"], covers=("b/*",))))

    def test_172_docs_and_an_empty_commit_undo_nothing(self):
        for changed in ([], ["README.md"]):
            with self.subTest(changed):
                resumed, before, moved, _ = self.on_another_commit(changed)
                report = core.Report(resumed=resumed, passed_before=before, moved=moved)
                self.assertTrue(report.done("lint", core.Check("lint", ["lint"])))

    def test_172_where_the_change_is_unknown_or_ready_itself_every_check_runs(self):
        cases = [
            ("a commit that is gone", self.on_another_commit([], status=128)),
            ("ready changed", self.on_another_commit(["a.py", "tools/ready/custom/checks.py"])),
            ("no commit", self.on_another_commit([], head=None)),
            ("no commit's name", self.on_another_commit([], head="--output=x")),
        ]
        for name, (resumed, before, moved, why) in cases:
            with self.subTest(name):
                self.assertEqual((resumed, before, moved), ([], [], []))
                self.assertIn("every check runs", why)

    # 172 a run that breaks on the new commit must not say the old one's checks passed on it
    def test_172_what_was_not_reached_is_not_carried_to_the_new_commit(self):
        resumed, before, moved, _ = self.on_another_commit(["a.swift"])
        report = core.Report(resumed=resumed, passed_before=before, moved=moved, keep=core.progress_of("def5678", []))
        report.done("docs tool", core.Check("docs tool", ["docs"], covers=("tools/*",)))
        report.fail("debug build", ["broke"])
        self.assertEqual(self.kept(), {"head": "def5678", "flags": [], "passed": ["docs tool"]})

    def test_4275_a_resumed_check_of_a_part_is_not_run(self):
        ran = []
        checks = [core.Check("lint", ["lint"]), core.Check("format", ["format"])]
        with mock.patch.object(core, "run", lambda command, **_kw: ran.append(command[0]) or (0, "")):
            report = core.Report(resumed=["lint"])
            core.run_checks(report, ["a.py"], checks)
        self.assertEqual((ran, report.skipped, report.failed), (["format"], ["lint"], []))

    def test_4275_ready_s_own_tests_are_skipped_once_passed(self):
        lint = importlib.import_module("lint")
        with mock.patch.object(core, "run", lambda *_a, **_kw: self.fail("ran")):
            report = core.Report(resumed=["ready's tests"])
            lint.check_self(report, ["tools/ready/core.py"])
        self.assertEqual(report.skipped, ["ready's tests"])

    def test_4275_resume_goes_on_a_whole_run_only(self):
        self.assertTrue(ready.parse(["--resume"]).resume)
        self.assertTrue(ready.parse(["--resume", "--basic", "--mark"]).resume)
        for other in (["--lint"], ["--branch"], ["--list"], ["--state", "coding"], ["--others"]):
            with self.subTest(other), self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                ready.parse(["--resume", *other])

    def test_4275_a_whole_run_starts_its_progress_over_and_resume_reads_it(self):
        with mock.patch.object(core, "git", lambda *_a: "abc"):
            report = ready.start_report(ready.parse([]))
            report.passed("lint")
            self.assertEqual(ready.start_report(ready.parse([])).resumed, [])
            self.assertEqual(self.kept()["passed"], [])
            again = ready.start_report(ready.parse([]))
            again.passed("lint")
            again.passed("lint")
            resumed = ready.start_report(ready.parse(["--resume"]))
            self.assertEqual(resumed.resumed, ["lint"])
            self.assertEqual(ready.start_report(ready.parse(["--resume", "--basic"])).resumed, [])
            self.assertIn("other flags", self.shown.getvalue())

    def test_4275_a_part_alone_keeps_no_progress(self):
        report = ready.start_report(ready.parse(["--lint"]))
        report.passed("lint")
        self.assertFalse(os.path.exists(core.PROGRESS))


class RunStateTests(unittest.TestCase):
    """3955 a whole run says it is running, then how it ended, on the pull request's labels."""

    def setUp(self):
        self.moves = []
        self.saved = (
            states.move,
            states.clear,
            branch.check,
            branch.default_branch,
            branch.changed_paths,
            core.load_custom,
            core.verdict,
            ready.mark,
        )
        states.move = lambda number, state: self.moves.append((number, state)) or 0
        self.cleared = []
        states.clear = lambda number: self.cleared.append(number) or 0
        self.labels = ["cloud"]
        branch.check = lambda *_: {"number": 7, "draft": True, "labels": self.labels}
        branch.default_branch = lambda: "master"
        branch.changed_paths = lambda _base: ["README.md"]
        core.load_custom = lambda: None
        self.status = 0
        core.verdict = lambda _report: self.status
        ready.mark = lambda request, label: self.moves.append((request["number"], label)) or 0
        self.conflicts = []
        self.merging = mock.patch.object(
            branch, "merge_faults", lambda _base: self.conflicts.pop(0) if self.conflicts else []
        )
        self.merging.start()
        self.addCleanup(self.merging.stop)
        self.free = [100 * GB]
        roomy = mock.patch.object(core, "free_bytes", lambda: self.free.pop(0) if len(self.free) > 1 else self.free[0])
        roomy.start()
        self.addCleanup(roomy.stop)

    def tearDown(self):
        (
            states.move,
            states.clear,
            branch.check,
            branch.default_branch,
            branch.changed_paths,
            core.load_custom,
            core.verdict,
            ready.mark,
        ) = self.saved

    def test_each_ending_leaves_its_state(self):
        for status, state in ((0, "ready"), (1, "bug fixing"), (2, "waiting for mac")):
            with self.subTest(state), mock.patch.object(core, "PLATFORM", "linux"):
                self.moves, self.status = [], status
                self.assertEqual(ready.main([]), status)
                self.assertEqual(self.moves, [(7, "ready running"), (7, state)])

    # 3976 a Mac that leaves checks leaves them for CI: a Mac never waits for a Mac
    def test_a_mac_leaves_what_it_cannot_run_to_ci(self):
        self.status = 2
        with mock.patch.object(core, "PLATFORM", "darwin"):
            ready.main([])
        self.assertEqual(self.moves, [(7, "ready running"), (7, "waiting for ci")])
        self.assertEqual(states.after_run(1, "darwin"), "bug fixing")

    # 3976 a PR marked done that passes again keeps no state, a failing one says so
    def test_a_marked_pull_request_that_passes_keeps_no_state(self):
        self.labels = [{"name": "mac"}, {"name": "done-full"}]
        self.assertEqual(ready.main([]), 0)
        self.assertEqual((self.moves, self.cleared), ([(7, "ready running")], [7]))
        self.moves, self.cleared, self.status = [], [], 1
        ready.main([])
        self.assertEqual((self.moves, self.cleared), ([(7, "ready running"), (7, "bug fixing")], []))

    # 4061 a conflict stops the run first: nothing is checked or labelled
    def test_a_conflict_stops_the_run_first(self):
        ran = []
        self.conflicts = [["conflicts with origin/master in a.py"]]
        core.verdict = lambda report: int(bool(report.failed))
        with mock.patch.object(branch, "check", lambda *_: ran.append("branch")), mock.patch("builtins.print"):
            self.assertEqual(ready.main(["--mark"]), 1)
            self.conflicts = [["conflicts with origin/master in a.py"]]
            self.assertEqual(ready.main(["--lint"]), 1)
        self.assertEqual((ran, self.moves), ([], []))

    # 4061 master moved while the branch was checked: the parts do not run, and the PR is bug fixing
    def test_a_conflict_before_the_parts_stops_them(self):
        ran = []
        self.conflicts = [[], ["conflicts with origin/master in a.py"]]
        core.verdict = lambda report: int(bool(report.failed))

        def parts(*_, **__):
            ran.append("parts")

        with mock.patch.object(ready, "check_parts", parts), mock.patch("builtins.print"):
            self.assertEqual(ready.main(["--basic", "--mark"]), 1)
            self.assertEqual(ready.main([]), 0)
        self.assertEqual(ran, ["parts"])
        self.assertEqual(self.moves[:2], [(7, "ready running"), (7, "bug fixing")])

    # 4282 free disk is judged after each merge check, the first and the one before the parts
    def test_free_disk_follows_each_merge_check(self):
        judged = []
        core.verdict = lambda report: int(bool(report.failed))
        with (
            mock.patch.object(core.Report, "judge", lambda _self, what, *_a: judged.append(what)),
            mock.patch.object(ready, "check_parts", lambda *_a, **_k: None),
        ):
            ready.main([])
        self.assertEqual(judged, ["merges into master", "free disk", "still merges into master", "still free disk"])

    # 4282 a PR title without its ticket stops the run before the parts, not after their minutes
    def test_a_branch_fault_starts_no_part(self):
        ran = []
        core.verdict = lambda report: int(bool(report.failed))

        def checked(report, *_):
            report.fail("pull request's words", ["the title must be `7 <sentence>`"])
            return {"number": 7, "draft": True, "labels": self.labels}

        with (
            mock.patch.object(branch, "check", checked),
            mock.patch.object(ready, "check_parts", lambda *_a, **_k: ran.append("parts")),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(ready.main(["--basic", "--mark"]), 1)
            self.assertEqual((ran, self.moves[-1]), ([], (7, "bug fixing")))
            # 4282 a part run alone checks no branch, so nothing stops it
            ready.main(["--lint"])
        self.assertEqual(ran, ["parts"])

    # 4282 a full Mac run with too little disk stops first: nothing is checked or labelled
    def test_a_full_disk_stops_the_run_first(self):
        ran = []
        self.free = [3 * GB]
        core.verdict = lambda report: int(bool(report.failed))
        with (
            mock.patch.object(core, "PLATFORM", "darwin"),
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}),
            mock.patch.object(branch, "check", lambda *_: ran.append("branch")),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(ready.main(["--mark"]), 1)
            # 4282 the same disk is room enough for a basic run
            self.assertEqual(ready.main(["--basic"]), 0)
        self.assertEqual(ran, ["branch"])

    # 4282 the disk filled during the branch checks: the parts do not start
    def test_a_full_disk_before_the_parts_stops_them(self):
        ran = []
        self.free = [100 * GB, 3 * GB]
        core.verdict = lambda report: int(bool(report.failed))
        with (
            mock.patch.object(core, "PLATFORM", "darwin"),
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}),
            mock.patch.object(ready, "check_parts", lambda *_a, **_k: ran.append("parts")),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(ready.main([]), 1)
        self.assertEqual(ran, [])
        self.assertEqual(self.moves[-1], (7, "bug fixing"))

    def test_marking_leaves_the_mark_instead(self):
        self.assertEqual(ready.main(["--basic", "--mark"]), 0)
        self.assertEqual(self.moves, [(7, "ready running"), (7, "done-basic")])

    def test_a_part_alone_or_a_request_from_a_file_labels_nothing(self):
        ready.main(["--lint"])
        ready.main(["--request", "pr.json"])
        self.assertEqual(self.moves, [])

    def test_a_state_is_set_alone(self):
        self.assertEqual(ready.parse(["--state", "coding"]).state, "coding")
        with self.assertRaises(SystemExit):
            ready.parse(["--state", "coding", "--mark"])
        with self.assertRaises(SystemExit):
            ready.parse(["--state", "done"])
        self.assertEqual(ready.main(["--state", "testing", "--pr", "9"]), 0)
        self.assertEqual(self.moves, [(9, "testing")])

    # 4055 handing over and taking over run alone, and read the PR's description
    def test_a_hand_over_and_a_take_over_run_alone(self):
        for flags in (["--hand-over", "--mark"], ["--hand-over", "--take-over"], ["--take-over", "--state", "coding"]):
            with self.subTest(flags), self.assertRaises(SystemExit):
                ready.parse(flags)
        handed = []
        request = {"number": 9, "body": "Continuation: tests"}
        with mock.patch.object(states, "hand_over", lambda *given: handed.append(given) or 0):
            with mock.patch.object(ready, "numbered", lambda _number: request):
                self.assertEqual(ready.main(["--hand-over", "--pr", "9"]), 0)
            with mock.patch.object(branch, "pull_request", lambda _given: request):
                self.assertEqual(ready.main(["--hand-over"]), 0)
        self.assertEqual(handed, [(9, "Continuation: tests")] * 2)
        with mock.patch.object(states, "take_over", lambda number, _body: handed.append(("taken", number)) or 0):
            with mock.patch.object(branch, "pull_request", lambda _given: None), mock.patch("builtins.print"):
                self.assertEqual(ready.main(["--take-over"]), 1)
            with mock.patch.object(ready, "numbered", lambda _number: request):
                self.assertEqual(ready.main(["--take-over", "--pr", "9"]), 0)
        self.assertEqual(handed[-1], ("taken", 9))


def dead_pid():
    """The pid of a process that has ended."""
    process = subprocess.Popen([sys.executable, "-c", ""])
    process.wait()
    return process.pid


class RunsTests(unittest.TestCase):
    """4486 one ready run per pull request, in a file every tree on the machine shares."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.object(runs, "FILE", os.path.join(self.folder.name, "home", ".ready", "runs.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def written(self):
        with open(runs.FILE) as file:
            return json.load(file)

    def write(self, entries):
        os.makedirs(os.path.dirname(runs.FILE), exist_ok=True)
        with open(runs.FILE, "w") as file:
            json.dump(entries, file)

    def other(self, pid=None, host=None, updated=None):
        return {
            "pid": os.getppid() if pid is None else pid,
            "host": host or socket.gethostname(),
            "folder": "/trees/rikimaps-second",
            "flags": ["--basic"],
            "updated": updated or runs.now(),
            "step": "build",
            "last": "✔ 4. lint",
            "pr": 4486,
        }

    def test_4486_the_pull_request_is_the_repo_and_branch_from_any_remote(self):
        cases = [
            ("https://github.com/skifahrer/rikimaps", "skifahrer/rikimaps"),
            ("https://github.com/skifahrer/rikimaps.git", "skifahrer/rikimaps"),
            ("git@github.com:skifahrer/rikimaps.git", "skifahrer/rikimaps"),
            ("http://proxy@127.0.0.1:8080/git/skifahrer/rikimaps/", "skifahrer/rikimaps"),
            ("rikimaps", "rikimaps"),
        ]
        for url, repo in cases:
            with self.subTest(url):
                self.assertEqual(runs.repo_of(url), repo)
        answers = {"remote": "git@github.com:skifahrer/rikimaps.git", "branch": "chore/x"}
        keys = []
        for root in ("/trees/rikimaps", "/trees/rikimaps-second", "/trees/rikimaps-third"):
            with mock.patch.object(core, "ROOT", root), mock.patch.object(core, "git", lambda *a: answers[a[0]]):
                keys.append(runs.key())
        self.assertEqual(keys, ["skifahrer/rikimaps:chore/x"] * 3)
        with mock.patch.object(core, "git", lambda *a: "" if a[0] == "remote" else "chore/x"):
            self.assertEqual(runs.key(), f"{os.path.basename(core.ROOT)}:chore/x")

    def test_4486_a_claim_writes_the_run_its_step_and_when(self):
        run = runs.Run("o/r:chore/x", ["--basic"])
        self.assertIsNone(run.claim())
        entry = self.written()["o/r:chore/x"]
        self.assertEqual(
            (entry["pid"], entry["host"], entry["folder"], entry["flags"], entry["step"], entry["pr"]),
            (os.getpid(), socket.gethostname(), core.ROOT, ["--basic"], "starting", None),
        )
        self.assertLess(runs.seconds_since(entry["updated"]), 5)
        run.update(pr=7)
        run.watch(step="lint")
        run.watch(last="✔ 3. lint")
        entry = self.written()["o/r:chore/x"]
        self.assertEqual((entry["pr"], entry["step"], entry["last"]), (7, "lint", "✔ 3. lint"))

    def test_4486_a_second_run_for_the_same_pull_request_is_refused(self):
        self.write({"o/r:chore/x": self.other()})
        run = runs.Run("o/r:chore/x", [])
        self.assertEqual(run.claim()["folder"], "/trees/rikimaps-second")
        run.update(step="lint")
        run.release()
        self.assertEqual(self.written()["o/r:chore/x"]["step"], "build")

    def test_4486_other_pull_requests_run_side_by_side(self):
        self.write({"o/r:chore/x": self.other()})
        self.assertIsNone(runs.Run("o/r:chore/y", []).claim())
        self.assertIsNone(runs.Run("o/other:chore/x", []).claim())
        self.assertEqual(sorted(self.written()), ["o/other:chore/x", "o/r:chore/x", "o/r:chore/y"])

    def test_4486_a_run_whose_process_is_gone_is_taken_over(self):
        stale = runs.now().replace(runs.now()[:4], "2000")
        cases = [
            ("ended here", self.other(pid=dead_pid()), False),
            ("no pid", {**self.other(), "pid": None}, False),
            ("alive here", self.other(), True),
            ("fresh elsewhere", self.other(pid=dead_pid(), host="another-mac"), True),
            ("stale elsewhere", self.other(host="another-mac", updated=stale), False),
            ("no time elsewhere", {**self.other(host="another-mac"), "updated": None}, False),
            ("not a record", ["x"], False),
        ]
        for name, entry, held in cases:
            with self.subTest(name):
                self.write({"o/r:chore/x": entry})
                run = runs.Run("o/r:chore/x", [])
                self.assertEqual(run.claim() is not None, held)
                if not held:
                    self.assertEqual(self.written()["o/r:chore/x"]["pid"], os.getpid())
                run.release()

    def test_4486_a_broken_or_missing_file_holds_no_run(self):
        for text in (None, "", "{", "[1, 2]", "null"):
            with self.subTest(text):
                if os.path.exists(runs.FILE):
                    os.remove(runs.FILE)
                if text is not None:
                    os.makedirs(os.path.dirname(runs.FILE), exist_ok=True)
                    with open(runs.FILE, "w") as file:
                        file.write(text)
                run = runs.Run("o/r:chore/x", [])
                self.assertIsNone(run.claim())
                run.release()
                self.assertEqual(self.written(), {})

    def test_4486_the_end_of_a_run_takes_only_its_own_entry_off(self):
        self.write({"o/r:chore/y": self.other()})
        run = runs.Run("o/r:chore/x", [])
        run.claim()
        run.release()
        run.release()
        self.assertEqual(list(self.written()), ["o/r:chore/y"])
        never = runs.Run("o/r:chore/z", [])
        never.update(step="lint")
        never.release()
        self.assertEqual(list(self.written()), ["o/r:chore/y"])

    def test_4486_the_report_tells_each_step_and_verdict(self):
        told = []
        report = core.Report(watch=lambda **fields: told.append(fields))
        quiet = mock.patch.object(core, "run", lambda *_a, **_k: (0, ""))
        with mock.patch("sys.stdout", new_callable=io.StringIO), quiet:
            report.step("lint")
            report.passed("branch")
            core.run_checks(report, ["a.py"], [core.Check("ruff", ["ruff"])])
        self.assertEqual(told, [{"step": "lint"}, {"last": "✔ 1. branch"}, {"step": "ruff"}, {"last": "✔ 2. ruff"}])
        core.Report().step("lint")

    def test_4486_the_listing_names_each_run_and_drops_the_gone(self):
        self.write({"o/r:chore/x": self.other(), "o/r:chore/gone": self.other(pid=dead_pid())})
        with mock.patch("sys.stdout", new_callable=io.StringIO) as shown:
            self.assertEqual(runs.listed(), 0)
        self.assertIn("o/r:chore/x #4486 (--basic) in /trees/rikimaps-second", shown.getvalue())
        self.assertIn("step build, last ✔ 4. lint", shown.getvalue())
        self.assertEqual(list(self.written()), ["o/r:chore/x"])
        self.write({})
        with mock.patch("sys.stdout", new_callable=io.StringIO) as shown:
            runs.listed()
        self.assertIn("No ready run going on", shown.getvalue())
        self.assertIn("unknown ago", runs.described("x", {}))

    def test_4486_three_trees_started_at_once_leave_one_running(self):
        claim = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import runs; runs.FILE = sys.argv[2];"
            "held = runs.Run('o/r:chore/x', []).claim(); print('held' if held else 'won', flush=True);"
            "time.sleep(0 if held else 3)"
        )
        started = [
            subprocess.Popen([sys.executable, "-c", claim, HERE, runs.FILE], stdout=subprocess.PIPE, text=True)
            for _ in range(3)
        ]
        said = sorted(process.communicate(timeout=30)[0].strip() for process in started)
        self.assertEqual(said, ["held", "held", "won"])

    def test_4486_ready_claims_first_and_a_held_pull_request_runs_nothing(self):
        name = "o/r:chore/x"
        self.write({name: self.other()})
        checked = mock.Mock(return_value=0)
        with (
            mock.patch.object(runs, "key", lambda: name),
            mock.patch.object(ready, "checked", checked),
            mock.patch("sys.stderr", new_callable=io.StringIO) as said,
        ):
            self.assertEqual(ready.main(["--basic"]), 3)
        checked.assert_not_called()
        self.assertIn("ready already runs for this pull request: o/r:chore/x #4486", said.getvalue())
        self.write({})
        seen = []
        with mock.patch.object(runs, "key", lambda: name):
            with mock.patch.object(ready, "checked", lambda _args, _run: seen.append(self.written()[name]) or 0):
                self.assertEqual(ready.main(["--basic"]), 0)
            broken = mock.patch.object(ready, "checked", mock.Mock(side_effect=KeyboardInterrupt))
            with broken, self.assertRaises(KeyboardInterrupt):
                ready.main([])
        self.assertEqual((seen[0]["flags"], self.written()), (["--basic"], {}))

    def test_4486_listing_and_labelling_claim_nothing(self):
        self.write({"o/r:chore/x": self.other()})
        with mock.patch.object(runs, "key", lambda: "o/r:chore/x"), mock.patch("builtins.print"):
            self.assertEqual(ready.main(["--list"]), 0)
            self.assertEqual(ready.main(["--runs"]), 0)
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", new_callable=io.StringIO):
            ready.parse(["--runs", "--mark"])


VERSION_PLACES = {
    "engine-ios": {"file": "P.swift", "release": r"download/(terrain-\w+)/", "sum": r'sum: "(\w+)"'},
    "map-style": {"file": "style.json", "sum": "sha256"},
}


class BelongsTests(unittest.TestCase):
    """165: what app-core can hold is written there, and nowhere else in NakedEarth."""

    IOS = belongs.REPOS["NakedEarth.xcodeproj"]
    ANDROID = belongs.REPOS["map/src/main/kotlin/com/nakedearthmaps/map"]
    UI = belongs.REPOS["Sources/NakedEarthUI"]
    RULE = "import MapsCore\n\n// a note\nenum Rules {\n    static let most = 3\n}\n"
    VIEW = "import UIKit\n\nfinal class Pin: UIView {}\n"

    def ios(self, text, path="NakedEarth/Map/One.swift"):
        return belongs.survey({path: text}, self.IOS).get(path, {})

    def test_165_an_apps_file_without_the_platform_is_counted_by_its_lines(self):
        self.assertEqual(self.ios(self.RULE), {belongs.UNTOUCHED: 3})
        self.assertEqual(self.ios(self.VIEW), {})
        self.assertEqual(self.ios("import Foundation\nlet s = URLSessionConfiguration.default\n"), {})
        self.assertEqual(self.ios("@preconcurrency import CoreLocation\nlet one = 1\n"), {})
        path = "map/src/main/kotlin/com/nakedearthmaps/map/One.kt"
        rule = "package com.nakedearthmaps.map\n\nimport com.nakedearthmaps.ui.GeoBox\n\nval most = 3\n"
        self.assertEqual(belongs.survey({path: rule}, self.ANDROID), {path: {belongs.UNTOUCHED: 2}})
        self.assertEqual(belongs.survey({path: "import android.view.View\n" + rule}, self.ANDROID), {})

    def test_165_a_shared_screen_needs_no_platform_and_tests_are_left_alone(self):
        self.assertEqual(belongs.survey({"Sources/NakedEarthUI/One.swift": self.RULE}, self.UI), {})
        for path in ("NakedEarthTests/One.swift", "NakedEarth/OneTests/A.swift", "docs/One.swift"):
            self.assertEqual(belongs.survey({path: self.RULE}, self.IOS), {}, path)
        path = "app/src/test/kotlin/One.kt"
        self.assertEqual(belongs.survey({path: "val most = 3"}, self.ANDROID), {})

    def test_165_each_kind_is_seen_beside_the_platform(self):
        for line, kind in (
            ("let y = log2(tan(latitude))", "map maths"),
            ("let earth = 6_371_008.8", "map maths"),
            ("let far = one.latitude - other.latitude", "coordinates worked out"),
            ("let held = box.minLon <= place.lon", "coordinates worked out"),
            ("let lat = min(max(point.latitude, low), high)", "coordinates worked out"),
            ("let form = ISO8601DateFormatter()", "a format read or written"),
            ("let read = try JSONSerialization.jsonObject(with: data)", "a format read or written"),
            ("if layer.regionOverlay == .settlements {}", "a layer judged"),
            ("extension GeoBox {", "a core type extended"),
            ("nonisolated public extension MapLayer {", "a core type extended"),
        ):
            with self.subTest(line):
                self.assertEqual(self.ios(self.VIEW + line), {kind: 1})
        kotlin = "import android.view.View\nfun GeoBox.nearest(point: Coordinate): Coordinate = point\n"
        path = "map/src/main/kotlin/com/nakedearthmaps/map/One.kt"
        self.assertEqual(belongs.survey({path: kotlin}, self.ANDROID), {path: {"a core type extended": 1}})

    def test_165_what_the_platform_needs_is_no_fault(self):
        for line in (
            "// box.minLon <= place.lon",
            "/* extension GeoBox {} */",
            "let at = CLLocationCoordinate2D(latitude: place.latitude, longitude: place.longitude)",
            "let kept = try JSONDecoder().decode(Ticket.self, from: data)",
            "extension UIImage {",
            "struct Station6371 {}",
        ):
            with self.subTest(line):
                self.assertEqual(self.ios(self.VIEW + line), {})
        own = self.VIEW + "struct Camera {}\nextension Camera {}"
        self.assertEqual(self.ios(own), {}, "a type of this repo's own")

    def test_165_only_what_a_branch_adds_fails(self):
        one, two = "NakedEarth/One.swift", "NakedEarth/Two.swift"
        held = {one: {belongs.UNTOUCHED: 40, "map maths": 1}}
        self.assertEqual(belongs.added(held, held, {}), [])
        self.assertEqual(belongs.added({one: {belongs.UNTOUCHED: 39}}, held, {}), [])
        self.assertEqual(belongs.added({}, held, {}), [])
        self.assertIn("grew from 40 to 41 lines", belongs.added({one: {belongs.UNTOUCHED: 41}}, held, {})[0])
        self.assertIn("map maths, 2 times for 1 before", belongs.added({one: {"map maths": 2}}, held, {})[0])
        self.assertIn("5 lines that need nothing", belongs.added({two: {belongs.UNTOUCHED: 5}}, held, {})[0])
        self.assertEqual(belongs.added({two: held[one]}, held, {}, {two: one}), [], "a file moved in the repo")
        self.assertEqual(belongs.added({two: held[one]}, held, {two: "why"}), [])
        self.assertIn("goes to app-core", belongs.told(["one"])[-1])
        self.assertEqual(belongs.told([]), [])

    def test_165_an_exception_needs_its_reason_here_and_in_the_pull_request(self):
        path, why = "NakedEarth/One.swift", "it answers a callback of the engine alone"
        now = {path: {belongs.UNTOUCHED: 5}}
        said = f"Before ready: nothing.\r\nStays out of app-core {path}: {why}\r\n"
        self.assertEqual(belongs.stays_faults({path: why}, {}, now, said), [])
        self.assertEqual(belongs.stays_faults({path: why}, {path: why}, now, None), [], "said when it was made")
        for body in ("", None, f"Stays out of app-core {path}: short"):
            self.assertIn("newly kept out", belongs.stays_faults({path: why}, {}, now, body)[0])
        self.assertIn("take it out", belongs.stays_faults({path: why}, {path: why}, {}, said)[0])
        self.assertEqual(belongs.stays_of(""), ({}, []))
        self.assertIn("too little", belongs.stays_of(json.dumps({path: "because"}))[1][0])
        for wrong in ("[1]", '{"a": 1}', "{"):
            self.assertEqual(len(belongs.stays_of(wrong)[1]), 1, wrong)

    def test_165_ready_compares_a_branch_with_its_base(self):
        with tempfile.TemporaryDirectory() as root, mock.patch.object(core, "ROOT", root):

            def git(*words):
                who = ["-c", "user.name=One", "-c", "user.email=one@made.test", "-c", "commit.gpgsign=false"]
                subprocess.run(["git", *who, *words], cwd=root, check=True, capture_output=True)

            def write(path, text):
                os.makedirs(os.path.dirname(os.path.join(root, path)), exist_ok=True)
                with open(os.path.join(root, path), "w", encoding="utf-8") as file:
                    file.write(text)

            git("init", "-q", "-b", "master")
            other = mock.Mock()
            belongs.check(other, "master")
            self.assertEqual(other.mock_calls, [], "a repo that is none of NakedEarth's")
            write("NakedEarth.xcodeproj/project.pbxproj", "")
            write("NakedEarth/Starý.swift", self.RULE)
            write("NakedEarth/Old.swift", self.RULE)
            git("add", ".")
            git("commit", "-q", "-m", "one")
            git("switch", "-q", "-c", "feature/x")
            git("mv", "NakedEarth/Old.swift", "NakedEarth/Moved.swift")
            report = mock.Mock()
            belongs.check(report, "master")
            self.assertEqual(report.judge.call_args.args[1], [])
            report.warn.assert_called_once()
            write("NakedEarth/New.swift", self.RULE)
            git("add", ".")
            belongs.check(report, "master")
            self.assertIn("NakedEarth/New.swift: 3 lines", report.judge.call_args.args[1][0])
            write("NakedEarth/Nový.swift", self.RULE)
            git("add", ".")
            belongs.check(report, "master")
            self.assertIn("Nový.swift: 3 lines", report.judge.call_args.args[1][1])


class VersionsTests(unittest.TestCase):
    """160: Riki Maps and NakedEarth run one engine, one core and one style."""

    OLD, NEW = 'download/terrain-1/ sum: "aa"', 'download/terrain-2/ sum: "bb"'
    STYLE = hashlib.sha256(b"{}").hexdigest()

    def held(self, pin, style="{}"):
        return versions.held(VERSION_PLACES, {"P.swift": pin, "style.json": style}.get)

    def named(self, release="terrain-2", total="bb"):
        return {"engine-ios": {"release": release, "sum": total}, "map-style": {"sum": self.STYLE}}

    def test_160_a_version_is_read_from_its_place_and_a_style_is_its_own_sum(self):
        self.assertEqual(self.held(self.NEW), self.named())
        with self.assertRaisesRegex(versions.PlaceError, "engine-ios: no release in P.swift"):
            self.held("nothing")
        with self.assertRaisesRegex(versions.PlaceError, "no sum in style.json"):
            self.held(self.NEW, None)

    def test_160_a_move_to_what_configs_names_passes_and_to_anything_else_fails(self):
        old, new = self.held(self.OLD), self.held(self.NEW)
        self.assertEqual(versions.judged(new, old, self.named()), ([], []))
        faults, warnings = versions.judged(new, old, self.named("terrain-3", "cc"))
        self.assertIn("release terrain-2 for terrain-3", faults[0])
        self.assertIn("change versions.json in configs first", faults[-1])
        self.assertEqual(warnings, [])

    def test_160_a_right_release_with_a_wrong_sum_fails(self):
        faults, _ = versions.judged(self.held(self.NEW), self.held(self.OLD), self.named(total="cc"))
        self.assertIn("sum bb for cc", faults[0])

    def test_160_a_branch_that_moves_nothing_is_only_told_it_is_behind(self):
        old = self.held(self.OLD)
        faults, warnings = versions.judged(old, old, self.named())
        self.assertEqual((faults, len(warnings)), ([], 1))

    def test_160_a_version_configs_does_not_name_is_no_version(self):
        now = self.held(self.NEW)
        self.assertIn("does not name it", versions.judged(now, {}, {"map-style": {"sum": self.STYLE}})[0][0])

    def told(self, now, before, wanted, places=None):
        """What ready says with this tree, this base and this answer from configs."""
        trees = {"now": {"P.swift": now, "style.json": "{}"}, "base": {"P.swift": before, "style.json": "{}"}}
        report = core.Report()
        with (
            mock.patch.object(versions, "places", lambda *_: VERSION_PLACES if places is None else places),
            mock.patch.object(versions, "in_tree", trees["now"].get),
            mock.patch.object(versions, "at", lambda _: trees["base"].get),
            mock.patch.object(versions, "named", lambda: wanted),
            mock.patch("sys.stdout", io.StringIO()) as out,
        ):
            versions.check(report, "origin/master")
        return report, out.getvalue()

    def test_160_ready_never_passes_in_silence_where_configs_cannot_be_asked(self):
        report, out = self.told(self.OLD, self.OLD, None)
        self.assertEqual((report.warned, report.left, report.passes), ([versions.NAME], [], []))
        self.assertIn("nothing was compared", out)
        report, out = self.told(self.NEW, self.OLD, None)
        self.assertEqual(report.left, [versions.NAME])
        self.assertIn("this branch moves a version", out)

    def test_160_ready_fails_a_lone_move_and_an_unreadable_place(self):
        self.assertEqual(self.told(self.NEW, self.OLD, self.named("terrain-3"))[0].failed, [versions.NAME])
        self.assertEqual(self.told("gone", self.OLD, self.named())[0].failed, [versions.NAME])
        self.assertEqual(self.told(self.NEW, None, self.named())[0].passes, [versions.NAME])

    def test_160_a_repo_that_runs_none_of_them_hears_nothing(self):
        report, out = self.told(self.OLD, self.OLD, None, places={})
        self.assertEqual((report.passes, report.warned, report.left, out), ([], [], [], ""))

    def test_160_no_tag_while_a_version_is_behind_unknown_or_unread(self):
        def faults(pin, wanted, places=VERSION_PLACES):
            read = {"P.swift": pin, "style.json": "{}"}.get
            with (
                mock.patch.object(versions, "places", lambda *_: places),
                mock.patch.object(versions, "in_tree", read),
                mock.patch.object(versions, "named", lambda: wanted),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                return versions.main(["--release"])

        self.assertEqual(faults(self.NEW, self.named()), 0)
        self.assertEqual(faults(self.OLD, self.named()), 1)
        self.assertEqual(faults(self.NEW, None), 1)
        self.assertEqual(faults(self.NEW, self.named(), places={}), 1)

    def test_160_an_answer_that_is_no_list_of_versions_is_no_answer(self):
        for answer in ((1, "gone"), (0, "<html>"), (0, "[]")):
            with mock.patch.object(core, "run", lambda *_, answer=answer: answer):
                self.assertIsNone(versions.named())


class RepositoryTests(unittest.TestCase):
    """189 ready keeps `master` the one default branch and deletes merged branches, against a real origin."""

    FULL = "o/app"

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.origin, self.tree = os.path.join(scratch.name, "origin.git"), os.path.join(scratch.name, "tree")
        self.default, self.pulls, self.asked, self.refused = "master", {}, [], ()
        self.git(scratch.name, "init", "-q", "--bare", "-b", "master", self.origin)
        self.git(scratch.name, "clone", "-q", self.origin, self.tree)
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            self.git(self.tree, "config", key, value)
        self.git(self.tree, "checkout", "-q", "-b", "master")
        self.commit("start")
        self.push("master")
        self.git(self.tree, "remote", "set-head", "origin", "master")
        for patch in (
            mock.patch.object(core, "ROOT", self.tree),
            mock.patch.object(states, "gh", self.gh),
            mock.patch.object(repository.shutil, "which", lambda _name: "/bin/gh"),
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, cwd, *arguments):
        done = subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def commit(self, name, text="x"):
        path = os.path.join(self.tree, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as file:
            file.write(text)
        self.git(self.tree, "add", "-A")
        self.git(self.tree, "commit", "-q", "-m", name)
        return self.git(self.tree, "rev-parse", "HEAD")

    def push(self, ref):
        self.git(self.tree, "push", "-q", "origin", f"HEAD:refs/heads/{ref}")

    def branches(self):
        return set(self.git(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())

    def pull(self, name, *, merge=True, base="master", repo=FULL, squash=False, state=None):
        """Branch `name` with a commit and its pull request, merged into `base` or not."""
        self.git(self.tree, "checkout", "-q", "-b", name, "origin/master")
        tip = self.commit(name.replace("/", "-"))
        self.push(name)
        number = len(self.pulls) + 1
        self.git(self.origin, "update-ref", f"refs/pull/{number}/head", tip)
        self.git(self.tree, "checkout", "-q", "master")
        if merge and base == "master" and not squash:
            self.git(self.tree, "merge", "-q", "--no-ff", "-m", "merge", name)
            self.push("master")
        self.pulls[number] = {
            "number": number,
            "state": state or ("closed" if merge else "open"),
            "merged_at": "2026-12-30" if merge else None,
            "head": {"ref": name, "sha": tip, "repo": {"full_name": repo}},
            "base": {"ref": base},
        }
        return number

    def gh(self, *arguments):
        method = arguments[1] if arguments[0] == "-X" else "GET"
        path = arguments[2] if arguments[0] == "-X" else arguments[0]
        fields = dict(value.split("=", 1) for value in arguments if "=" in value and not value.startswith("repos/"))
        path = path[len("repos/{owner}/{repo}") :]
        self.asked.append((method, path))
        if (method, path) in self.refused:
            return 1, "HTTP 403"
        if path == "":
            self.default = fields.get("default_branch", self.default)
            return 0, json.dumps({"full_name": self.FULL, "default_branch": self.default})
        if path == "/branches/main/rename":
            self.git(self.origin, "branch", "-m", "main", fields["new_name"])
            self.default = fields["new_name"]
            return 0, "{}"
        if path == "/merges":
            self.git(self.tree, "fetch", "-q", "origin")
            self.git(self.tree, "checkout", "-q", "-B", "merging", "origin/" + fields["base"])
            self.git(self.tree, "merge", "-q", "-m", "merge", "origin/" + fields["head"])
            self.push(fields["base"])
            return 0, "{}"
        if path.startswith("/compare/"):
            base, head = path[len("/compare/") :].split("...")
            return 0, json.dumps({"ahead_by": int(self.git(self.origin, "rev-list", "--count", f"{base}..{head}"))})
        if path.startswith("/pulls?state=open"):
            return 0, json.dumps([pull for pull in self.pulls.values() if pull["state"] == "open"])
        if path.startswith("/pulls?state=closed"):
            name = path.split("head=o:")[1]
            found = [p for p in self.pulls.values() if p["state"] == "closed" and p["head"]["ref"] == name]
            return 0, json.dumps(found)
        pull = self.pulls[int(path.split("/")[-1])]
        pull["base"]["ref"] = fields.get("base", pull["base"]["ref"])
        return 0, json.dumps(pull)

    def settled(self):
        """The report of one run, its lines, and origin's branches after it."""
        report, out = core.Report(), io.StringIO()
        with mock.patch("sys.stdout", out):
            SETTLE(report)
        self.assertEqual(report.failed, [], "tidying never stops a pull request")
        return report, out.getvalue(), self.branches()

    def with_main(self, *, ahead=0):
        """A `main` beside `master`, `ahead` commits past it."""
        self.git(self.tree, "checkout", "-q", "-B", "main", "origin/master")
        for index in range(ahead):
            self.commit(f"late-{index}")
        self.push("main")
        self.git(self.tree, "checkout", "-q", "master")

    def only_main(self):
        self.git(self.tree, "push", "-q", "origin", "HEAD:refs/heads/main")
        self.git(self.origin, "symbolic-ref", "HEAD", "refs/heads/main")
        self.git(self.tree, "push", "-q", "origin", ":refs/heads/master")
        self.git(self.tree, "fetch", "-q", "--prune", "origin")
        self.git(self.tree, "remote", "set-head", "origin", "main")
        self.default = "main"

    # 189 a merged branch goes, by a merge commit or a squash, and a second run finds nothing
    def test_189_merged_branches_are_deleted(self):
        self.pull("bug/one")
        self.pull("bug/two", squash=True)
        report, out, left = self.settled()
        self.assertEqual(left, {"master"})
        self.assertIn("2 deleted on origin", out)
        report, out, left = self.settled()
        self.assertEqual((left, report.warned), ({"master"}, []))
        self.assertIn("none to delete on origin", out)

    # 189 what is open, closed unmerged, never a pull request's, or another's to keep stays
    def test_189_branches_with_a_use_stay(self):
        self.pull("bug/open", merge=False)
        self.pull("bug/dropped", merge=False, state="closed")
        self.pull("upstream")
        self.pull("pin/core")
        self.pull("bug/of-a-fork", repo="fork/app", squash=True)
        self.pull("bug/base")
        self.pull("bug/stacked", merge=False, base="bug/base")
        self.pull("bug/into-another", base="bug/base")
        self.git(self.tree, "checkout", "-q", "-b", "bug/no-pull", "master")
        self.commit("no-pull")
        self.push("bug/no-pull")
        before = self.branches()
        self.assertEqual(self.settled()[2], before)

    # 189 commits pushed after the merge would be lost with the branch
    def test_189_a_branch_with_later_commits_stays_until_they_are_merged(self):
        self.pull("bug/late")
        self.git(self.tree, "checkout", "-q", "bug/late")
        self.commit("later")
        self.push("bug/late")
        self.git(self.tree, "checkout", "-q", "master")
        self.assertIn("bug/late", self.settled()[2])
        self.git(self.tree, "merge", "-q", "--no-ff", "-m", "merge", "bug/late")
        self.push("master")
        self.assertNotIn("bug/late", self.settled()[2])

    # 189 the branch a run stands on is not pulled away under it
    def test_189_the_branch_checked_out_stays(self):
        self.pull("bug/mine")
        self.git(self.tree, "checkout", "-q", "bug/mine")
        self.assertIn("bug/mine", self.settled()[2])

    # 189 a branch pushed to between the judging and the deleting is left whole
    def test_189_a_branch_that_moved_meanwhile_is_not_deleted(self):
        self.pull("bug/raced")
        tip = self.git(self.origin, "rev-parse", "bug/raced")
        self.git(self.tree, "checkout", "-q", "bug/raced")
        self.commit("raced")
        self.push("bug/raced")
        self.assertEqual(repository.delete({"bug/raced": tip}), [])
        self.assertIn("bug/raced", self.branches())

    # 189 a cloud session may not delete there: it warns, and looks at no second batch
    def test_189_a_refusal_only_warns(self):
        for name in ("bug/a", "bug/b", "bug/c"):
            self.pull(name)
        hook = os.path.join(self.origin, "hooks", "pre-receive")
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w") as file:
            file.write("#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o700)
        pushes, real = [], core.run

        def counted(command, **more):
            pushes.extend([command] if command[:2] == ["git", "push"] else [])
            return real(command, **more)

        with mock.patch.object(repository, "BATCH", 2), mock.patch.object(core, "run", counted):
            report, out, left = self.settled()
        self.assertEqual((len(left), len(pushes), report.warned), (4, 1, ["merged branches"] * 2))
        self.assertIn("2 not deleted", out)
        self.assertIn("1 more to look at", out)

    def test_189_the_lookups_of_one_run_have_a_limit(self):
        for name in ("bug/a", "bug/b", "bug/c"):
            self.pull(name)
        with mock.patch.object(repository, "LOOKED_UP", 2):
            _, out, left = self.settled()
            self.assertEqual(left, {"bug/c", "master"})
            self.assertIn("1 more to look at", out)
            self.assertEqual(self.settled()[2], {"master"})

    # 189 configs kept an old `main` beside its default `master`
    def test_189_a_main_that_master_holds_is_deleted(self):
        self.with_main()
        _, out, left = self.settled()
        self.assertEqual(left, {"master"})
        self.assertIn("`main` deleted", out)

    def test_189_a_main_with_commits_of_its_own_or_an_open_pull_request_stays(self):
        self.with_main(ahead=2)
        _, out, left = self.settled()
        self.assertEqual(left, {"main", "master"})
        self.assertIn("2 commits `master` lacks", out)
        self.with_main_force_back()
        self.pull("bug/onto-main", merge=False, base="main")
        _, out, left = self.settled()
        self.assertIn("main", left)
        self.assertIn("an open pull request uses it", out)

    def with_main_force_back(self):
        self.git(self.tree, "push", "-q", "-f", "origin", "master:refs/heads/main")

    # 189 ferrostar's one branch was `main`: it is renamed, and this checkout follows
    def test_189_a_default_main_is_renamed(self):
        self.only_main()
        self.assertEqual(branch.default_branch(), "main")
        _, out, left = self.settled()
        self.assertEqual((left, self.default), ({"master"}, "master"))
        self.assertEqual(branch.default_branch(), "master")
        self.assertIn("now `master`", out)

    # 189 a workflow that starts on `main` alone would never start again
    def test_189_a_rename_waits_for_the_workflows(self):
        self.commit(".github/workflows/ci.yml", "on:\n  push:\n    branches: [ main ]\n")
        self.commit(".github/workflows/pages.yml", "on:\n  push:\n    branches:\n      - main\n")
        self.commit(".github/workflows/other.yml", "jobs:\n  the-main-one:\n    name: main\n")
        self.only_main()
        _, out, left = self.settled()
        self.assertEqual(left, {"main"})
        self.assertIn("ci.yml, .github/workflows/pages.yml name `master`", out)
        self.commit(".github/workflows/ci.yml", "on:\n  push:\n    branches: [ main, master ]\n")
        self.commit(".github/workflows/pages.yml", "on:\n  push:\n    branches:\n      - master\n")
        self.push("main")
        self.assertEqual(self.settled()[2], {"master"})

    # 189 both exist and `main` is the default: merged into `master`, switched, retargeted, deleted
    def test_189_a_default_main_beside_a_master_is_merged_into_it(self):
        self.with_main(ahead=1)
        self.commit("only-on-master")
        self.push("master")
        self.pull("bug/open", merge=False, base="main")
        self.default = "main"
        self.settled()
        self.assertEqual((self.branches(), self.default), ({"master", "bug/open"}, "master"))
        self.assertEqual(self.pulls[1]["base"]["ref"], "master")
        files = self.git(self.origin, "ls-tree", "--name-only", "master").split()
        self.assertLessEqual({"late-0", "only-on-master"}, set(files))

    def test_189_each_refused_step_leaves_every_branch(self):
        root = "PATCH", ""
        for refused, both in ((("POST", "/branches/main/rename"), False), (("POST", "/merges"), True), (root, True)):
            with self.subTest(refused):
                self.setUp()
                if both:
                    self.with_main(ahead=1)
                    self.default = "main"
                else:
                    self.only_main()
                self.refused, before = (refused,), self.branches()
                report, _, left = self.settled()
                self.assertEqual((left, self.default, report.warned), (before, "main", ["repository"]))

    # 189 without GitHub's answers nothing is judged, so nothing is deleted
    def test_189_nothing_is_deleted_blind(self):
        self.pull("bug/one")
        self.with_main()
        before = self.branches()
        for refused in (("GET", ""), ("GET", "/pulls?state=open&per_page=100&page=1")):
            with self.subTest(refused):
                self.refused = (refused,)
                report, _, left = self.settled()
                self.assertEqual((left, report.warned), (before, ["repository"]))
        self.refused = (("GET", "/pulls/1"), ("GET", "/compare/master...main"))
        self.assertIn("main", self.settled()[2])

    def test_189_a_workflow_or_a_machine_without_gh_tidies_nothing(self):
        self.pull("bug/one")
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            self.assertIn("bug/one", self.settled()[2])
        with mock.patch.object(repository.shutil, "which", lambda _name: None):
            self.assertIn("bug/one", self.settled()[2])
        self.assertEqual(self.asked, [])

    # 189 only a whole run tidies: a part, a list or a given request asks GitHub nothing
    def test_189_only_a_whole_run_tidies(self):
        for arguments, times in (([], 1), (["--basic"], 1), (["--lint"], 0), (["--list"], 0), (["--request", "p"], 0)):
            calls = []
            with (
                self.subTest(arguments),
                mock.patch.object(repository, "settle", calls.append),
                mock.patch.object(ready, "merges", lambda *_: False),
                mock.patch.object(core, "load_custom", lambda: None),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                ready.main(arguments)
                self.assertEqual(len(calls), times)


if __name__ == "__main__":
    unittest.main()
