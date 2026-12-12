"""Tests for lost_commits.py on a throwaway repository and its bare origin."""

import os
import subprocess
import tempfile
import unittest

import lost_commits

REPO = "owner/repo"


def run(cwd, *args):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class Repository:
    """A clone of a bare origin, with master and pull request branches to push."""

    def __init__(self, root):
        self.origin = os.path.join(root, "origin.git")
        self.work = os.path.join(root, "work")
        run(root, "git", "init", "-q", "--bare", "-b", "master", self.origin)
        run(root, "git", "clone", "-q", self.origin, self.work)
        for key, value in (("user.name", "t"), ("user.email", "t@t"), ("commit.gpgsign", "false")):
            run(self.work, "git", "config", key, value)
        self.commit("a.txt", "one\ntwo\nthree\n", "start")
        run(self.work, "git", "push", "-q", "origin", "HEAD:master")

    def git(self, *args):
        return run(self.work, "git", *args)

    def commit(self, name, text, message):
        with open(os.path.join(self.work, name), "w") as file:
            file.write(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def branch(self, ref, start="master"):
        self.git("checkout", "-q", "-B", ref, f"origin/{start}" if start == "master" else start)

    def push(self, ref):
        self.git("push", "-q", "-f", "origin", f"HEAD:{ref}")
        self.git("fetch", "-q", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*")

    def merge_into_master(self, ref):
        self.git("checkout", "-q", "-B", "master", "origin/master")
        self.git("merge", "-q", "--no-ff", "--no-edit", f"origin/{ref}")
        self.push("master")

    def branches(self):
        out = self.git("for-each-ref", "--format=%(refname:strip=3) %(objectname)", "refs/remotes/origin")
        return {
            name: sha
            for name, sha in (line.rsplit(" ", 1) for line in out.splitlines())
            if name not in ("HEAD", "master")
        }


def pull(number, ref, sha, merged="2026-12-01T00:00:00Z", repo=REPO):
    return {"number": number, "merged_at": merged, "head": {"ref": ref, "sha": sha, "repo": {"full_name": repo}}}


class LostCommitsTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.repo = Repository(self.scratch.name)
        self.cwd = os.getcwd()
        os.chdir(self.repo.work)
        self.comments = {}

    def tearDown(self):
        os.chdir(self.cwd)
        self.scratch.cleanup()

    def merged_feature(self, ref="feature/x"):
        """A pull request branch merged into master; its merged head's sha."""
        self.repo.branch(ref)
        head = self.repo.commit("b.txt", "b\n", "feat: the feature")
        self.repo.push(ref)
        self.repo.merge_into_master(ref)
        self.repo.git("checkout", "-q", ref)
        return head

    def report(self, pulls):
        return lost_commits.report(REPO, "master", pulls, lambda n: self.comments.get(n, []), self.repo.branches())

    # 45 a commit pushed after the merge reaches no branch but its own
    def test_a_commit_after_the_merge_is_reported(self):
        head = self.merged_feature()
        self.repo.commit("b.txt", "b\nlater\n", "fix: pushed after the merge")
        self.repo.push("feature/x")
        lines = self.report([pull(7, "feature/x", head)])
        self.assertEqual(lines[0], "- #7 `feature/x`: 1 commit, changes 1 file")
        self.assertIn("fix: pushed after the merge", lines[1])

    # 45 a branch merged whole has nothing lost
    def test_a_branch_merged_whole_is_quiet(self):
        head = self.merged_feature()
        self.assertEqual(self.report([pull(7, "feature/x", head)]), [])

    # 45 a late commit picked onto master by another pull request is not lost
    def test_a_commit_picked_onto_master_is_quiet(self):
        head = self.merged_feature()
        late = self.repo.commit("b.txt", "b\nlater\n", "fix: pushed after the merge")
        self.repo.push("feature/x")
        self.repo.git("checkout", "-q", "-B", "master", "origin/master")
        self.repo.git("cherry-pick", late)
        self.repo.push("master")
        self.assertEqual(self.report([pull(7, "feature/x", head)]), [])

    # 45 the same change made again on master, by another commit, is not lost either
    def test_a_change_master_made_by_itself_is_quiet(self):
        head = self.merged_feature()
        self.repo.commit("b.txt", "b\nlater\n", "fix: pushed after the merge")
        self.repo.push("feature/x")
        self.repo.git("checkout", "-q", "-B", "master", "origin/master")
        self.repo.commit("b.txt", "b\nlater\n", "fix: the same, written again")
        self.repo.commit("c.txt", "c\n", "feat: more on master")
        self.repo.push("master")
        self.assertEqual(self.report([pull(7, "feature/x", head)]), [])

    # 45 a late change master has since rewritten conflicts, and is still reported
    def test_a_late_commit_that_conflicts_is_reported(self):
        head = self.merged_feature()
        self.repo.commit("a.txt", "one\nTWO\nthree\n", "fix: late")
        self.repo.push("feature/x")
        self.repo.git("checkout", "-q", "-B", "master", "origin/master")
        self.repo.commit("a.txt", "one\n2\nthree\n", "fix: master's own")
        self.repo.push("master")
        self.assertEqual(
            self.report([pull(7, "feature/x", head)])[0],
            "- #7 `feature/x`: 1 commit, conflicts with the default branch",
        )

    # 45 master merged into the branch afterwards is no lost commit
    def test_master_merged_into_the_branch_is_quiet(self):
        head = self.merged_feature()
        self.repo.git("checkout", "-q", "-B", "master", "origin/master")
        self.repo.commit("c.txt", "c\n", "feat: more on master")
        self.repo.push("master")
        self.repo.git("checkout", "-q", "feature/x")
        self.repo.git("merge", "-q", "--no-edit", "origin/master")
        self.repo.push("feature/x")
        self.assertEqual(self.report([pull(7, "feature/x", head)]), [])

    # 45 a comment marking the branch's tip silences it, until the branch moves on
    def test_a_marked_tip_is_quiet_until_the_branch_moves(self):
        head = self.merged_feature()
        tip = self.repo.commit("b.txt", "b\nlater\n", "fix: pushed after the merge")
        self.repo.push("feature/x")
        self.comments[7] = [{"body": f"Superseded by #9.\n<!-- lost-commits checked: {tip[:12]} -->"}]
        self.assertEqual(self.report([pull(7, "feature/x", head)]), [])
        self.repo.commit("b.txt", "b\nlater\nagain\n", "fix: pushed later still")
        self.repo.push("feature/x")
        self.assertEqual(len(self.report([pull(7, "feature/x", head)])), 3)

    # 45 a deleted branch, a fork's, an unmerged one and master itself are not looked at
    def test_what_is_not_a_merged_branch_here_is_skipped(self):
        head = self.merged_feature()
        self.repo.commit("b.txt", "b\nlater\n", "fix: pushed after the merge")
        self.repo.push("feature/x")
        closed = pull(8, "feature/x", head, merged=None)
        fork = pull(9, "feature/x", head, repo="someone/repo")
        gone = pull(10, "feature/gone", head)
        own = pull(11, "master", head)
        self.assertEqual(self.report([closed, fork, gone, own]), [])

    # 45 a branch merged twice is read from its last merge only
    def test_a_reused_branch_counts_from_its_last_merge(self):
        first = self.merged_feature()
        second = self.repo.commit("b.txt", "b\nsecond\n", "feat: second round")
        self.repo.push("feature/x")
        self.repo.merge_into_master("feature/x")
        pulls = [
            pull(7, "feature/x", first, "2026-12-01T00:00:00Z"),
            pull(8, "feature/x", second, "2026-12-02T00:00:00Z"),
        ]
        self.assertEqual(self.report(pulls), [])

    def test_the_marker_reads_a_short_or_whole_sha(self):
        tip = "0123456789abcdef0123456789abcdef01234567"
        for written in (tip[:7], tip):
            self.assertTrue(lost_commits.acknowledged([{"body": f"<!-- lost-commits checked: {written} -->"}], tip))
        self.assertFalse(lost_commits.acknowledged([{"body": "<!-- lost-commits checked: fedcba9 -->"}], tip))
        self.assertFalse(lost_commits.acknowledged([{"body": None}, {}], tip))


if __name__ == "__main__":
    unittest.main()
