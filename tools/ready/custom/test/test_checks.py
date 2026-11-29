#!/usr/bin/env python3
"""Tests for ferrostar's own checks in tools/ready/custom/.

python3 tools/ready/custom/test/test_checks.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)
import core  # noqa: E402

checks = core.load_custom()


def named(name):
    return next(check for check in checks.CHECKS if check.name == name)


def reached(paths, part=None):
    return [c.name for c in checks.CHECKS if core.covered(c, paths) and part in (None, c.part)]


class FerrostarChecksTests(unittest.TestCase):
    """22: the checks ready_repo.py ran, moved into custom/ and sorted into parts."""

    # 22 lint and format run before any tests, and each part's tests wait on them
    def test_lint_comes_first_and_tests_are_the_unit_part(self):
        for check in checks.CHECKS:
            with self.subTest(check.name):
                tests = check.name.startswith("unit tests")
                self.assertEqual(check.part, "unit" if tests else "lint")
                self.assertEqual(check.waits, tests)

    # 22 clippy sees only the Rust files the branch touched, as upstream's warnings stay
    def test_clippy_gets_the_rust_files_changed(self):
        clippy = named("clippy")
        self.assertTrue(clippy.on_paths)
        self.assertEqual(core.covered(clippy, ["common/src/lib.rs", "common/Cargo.toml"]), ["common/src/lib.rs"])

    # 22 a change to the Rust core reaches every platform's tests that bind it
    def test_rust_reaches_every_platforms_tests(self):
        self.assertEqual(
            reached(["common/src/lib.rs"], "unit"),
            ["unit tests, Rust", "unit tests, Android", "unit tests, Apple", "unit tests, web"],
        )

    # 22 a Swift change runs Swift's checks alone
    def test_swift_runs_swift_checks(self):
        self.assertEqual(reached(["apple/Sources/A.swift"]), ["SwiftLint", "format, Swift", "unit tests, Apple"])

    # 22 the Apple tests need a Mac with a simulator, so a basic run leaves them to the full one
    def test_apple_tests_need_a_mac_and_a_simulator(self):
        apple = named("unit tests, Apple")
        self.assertEqual(apple.needs, "darwin")
        self.assertTrue(apple.simulator)
        self.assertEqual([c.name for c in checks.CHECKS if c.simulator], ["unit tests, Apple"])

    # 22 ready's own tests run from the shared lint part, not from a check of this repo
    def test_no_check_runs_the_old_ready_tests(self):
        self.assertEqual([c.name for c in checks.CHECKS if "ready" in " ".join(c.command)], [])


if __name__ == "__main__":
    unittest.main()
