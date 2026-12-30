# Generated from nakedearth-maps/configs: edit there.
"""What every part of ready shares: a check, running one, the report and its verdict."""

import contextlib
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LOGS = os.path.join(ROOT, ".build", "ready")
# 4275 what a whole run passed so far, kept as it goes so a broken run can be resumed
PROGRESS = os.path.join(LOGS, "progress.json")
COMMAND = "tools/ready/ready.py"
# READY_PLATFORM=linux tries the Linux run on a Mac.
PLATFORM = os.environ.get("READY_PLATFORM", sys.platform)
STEP_LIMIT = 15 * 60
# The parts a check belongs to, cheapest first; each has a flag of its own.
PARTS = ("lint", "build", "unit")
# 3889 a basic run leaves what needs a simulator to the full one, and can still mark a PR ready
BASIC = False
# 4066 ready sets it to ask again whether the branch merges: before a Release build, say
MERGE_GUARD = None
# 4282 a full run on a Mac builds clean and in Release, and a full disk fails it midway
FULL_RUN_FREE_GB = 15
# under this a full run on a Mac still runs, but the user is told to free disk before it stops
FULL_RUN_WARN_GB = 20


@dataclass
class Check:
    """A repo's check: `covers` globs the paths that run it, `needs` a platform or a program.

    `part` is one of PARTS; a `simulator` check waits for the full run. `tool` is a pinned Python
    package, `ruff==0.16.10`, installed into .build/tools for it; `on_paths` hands it the changed
    paths it covers; `merges_first` asks again whether the branch merges before it starts.
    """

    name: str
    command: list
    covers: tuple = ("*",)
    needs: str = None
    limit: int = STEP_LIMIT
    waits: bool = False
    tool: str = None
    on_paths: bool = False
    part: str = "lint"
    simulator: bool = False
    merges_first: bool = False


def disk_faults(free_bytes, platform=None, basic=None, ci=None):
    """Too little free disk for a full run on a Mac outside CI; any other run needs no minimum."""
    platform = platform or PLATFORM
    basic = BASIC if basic is None else basic
    ci = os.environ.get("GITHUB_ACTIONS") == "true" if ci is None else ci
    free = free_bytes / 1024**3
    if platform != "darwin" or basic or ci or free >= FULL_RUN_FREE_GB:
        return []
    return [
        f"{free:.1f} GB free, a full run on a Mac needs {FULL_RUN_FREE_GB} GB",
        "free disk (old .build trees, DerivedData, simulators) and run again",
    ]


def disk_warnings(free_bytes, platform=None, basic=None, ci=None):
    """Free disk near the full run's minimum on a Mac outside CI; basic, Linux and CI runs ignore it."""
    platform = platform or PLATFORM
    basic = BASIC if basic is None else basic
    ci = os.environ.get("GITHUB_ACTIONS") == "true" if ci is None else ci
    free = free_bytes / 1024**3
    if platform != "darwin" or basic or ci or not FULL_RUN_FREE_GB <= free < FULL_RUN_WARN_GB:
        return []
    return [
        (
            f"{free:.1f} GB free, under {FULL_RUN_WARN_GB} GB: tell the user to free disk now"
            f" (old .build trees, DerivedData, simulators), since a full run stops under {FULL_RUN_FREE_GB} GB"
        )
    ]


def free_bytes():
    return shutil.disk_usage(ROOT).free


def still_merges(report):
    """Whether the branch still merges and the disk still has room, asked before a long step."""
    return MERGE_GUARD(report) if MERGE_GUARD else True


def code_paths(paths):
    """The changed paths that run checks: all but docs."""
    return [path for path in paths if not path.endswith(".md")]


def covered(check, paths):
    """The paths `check` covers."""
    return [path for path in paths if any(fnmatch.fnmatch(path, glob) for glob in check.covers)]


def missing(needs, platform=None):
    """Why this machine cannot run a check that `needs` a platform or a program, or None."""
    platform = platform or PLATFORM
    if not needs:
        return None
    if needs in ("darwin", "linux", "win32"):
        return None if needs == platform else f"runs on {needs}"
    return None if shutil.which(needs) else f"needs {needs}, which is not installed here"


def tool_path(requirement):
    """The bin folder of a venv in .build/tools holding `requirement`, made the first time."""
    venv = os.path.join(ROOT, ".build", "tools", re.sub(r"[^A-Za-z0-9.]+", "-", requirement))
    bin_dir = os.path.join(venv, "bin")
    if not os.path.isfile(os.path.join(venv, "done")):
        for command in (
            [sys.executable, "-m", "venv", venv],
            [os.path.join(bin_dir, "python"), "-m", "pip", "install", "--quiet", requirement],
        ):
            status, output = run(command)
            if status != 0:
                return None, output
        open(os.path.join(venv, "done"), "w").close()
    return bin_dir, ""


def took(seconds):
    """A span as a step's line says it: `42s`, `3m 05s`, `1h 02m`."""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"


def run(command, log=None, env=None, shown=None, limit=None):
    """(exit status, output), stopped after `limit` seconds; `shown(line)` prints a line as it comes."""
    if command[0] != "gh":
        return joined(command, log, env, shown, limit)
    # 127 gh adds hints for agents to stderr, which must not end up in the JSON read from it
    with tempfile.TemporaryFile("w+") as apart:
        status, output = joined(command, log, env, shown, limit, errors=apart)
        apart.seek(0)
        return status, output + (apart.read() if status != 0 else "")


def joined(command, log=None, env=None, shown=None, limit=None, *, errors=subprocess.STDOUT):
    """`run`, its errors among the output unless `errors` is a file of their own."""
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
            env={**os.environ, **(env or {})},
            start_new_session=True,
        )
    except FileNotFoundError as absent:
        return 127, f"{absent.filename}: not installed here\n"
    stopped = threading.Event()

    def stop():
        stopped.set()
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)

    timer = threading.Timer(limit, stop) if limit else None
    if timer:
        timer.start()
    lines = []
    for line in process.stdout:
        lines.append(line)
        if shown and shown(line):
            print("    " + line.rstrip(), flush=True)
    process.stdout.close()
    status = process.wait()
    if timer:
        timer.cancel()
    output = "".join(lines)
    if stopped.is_set():
        output += f"\nstopped after {took(limit)}, the limit of {log or command[0]}\n"
        status = 124
    if log:
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, log), "w") as file:
            file.write(output)
    return status, output


def git(*arguments):
    return run(["git", *arguments])[1].strip()


class Report:
    """The checks' verdicts, each numbered in the order it came; `resumed` names those to skip.

    `passed_before` and `moved` are what passed on another commit, and the paths changed since.
    """

    def __init__(self, clock=time.monotonic, resumed=(), keep=None, watch=None, *, passed_before=(), moved=()):
        self.failed = []
        self.left = []
        self.spared = []
        self.warned = []
        self.passes = []
        self.skipped = []
        self.resumed = list(resumed)
        self.passed_before = list(passed_before)
        self.moved = list(moved)
        self.keep = keep
        # 4486 told the step now running and each verdict line, for the runs file trees share
        self.watch = watch
        self.number = 0
        self.clock = clock
        self.started = self.last = clock()

    def spent(self):
        """The time since the step before, when it is worth saying."""
        now = self.clock()
        spent, self.last = now - self.last, now
        return f" ({took(spent)})" if spent >= 1 else ""

    def numbered(self, mark, what):
        self.number += 1
        line = f"{mark} {self.number}. {what}"
        if self.watch:
            self.watch(last=line)
        return line

    def step(self, what):
        """The step that starts now, told to the watcher."""
        if self.watch:
            self.watch(step=what)

    def passed(self, what, note=""):
        self.passes.append(what)
        print(self.numbered("✔", what) + (f": {note}" if note else "") + self.spent(), flush=True)
        if self.keep:
            self.keep(self)

    def done(self, what, check=None):
        """4275 whether a resumed run skips `what`, which passed in the run it resumes."""
        # 172 on another commit only a check that says what it covers can still hold
        unchanged = check and what in self.passed_before and not covered(check, self.moved)
        if what not in self.resumed and not unchanged:
            return False
        self.skipped.append(what)
        self.passed(what, "passed in the run resumed, skipped")
        return True

    def fail(self, what, faults):
        self.failed.append(what)
        print(self.numbered("✘", what) + self.spent(), flush=True)
        for fault in faults:
            print(f"    {fault}")
        if self.keep:
            self.keep(self)

    def leave(self, what, why):
        """A check this machine cannot run; the branch waits for one that can."""
        self.left.append(what)
        print(self.numbered("…", what) + f": {why}", flush=True)

    def warn(self, what, why):
        """3955 something to set right that does not stop the branch being ready."""
        self.warned.append(what)
        print(f"! {what}: {why}", flush=True)

    def spare(self, what):
        """A check a basic run leaves to the full one: neither passed nor waiting on a machine."""
        self.spared.append(what)
        print(self.numbered("·", what) + ": the full ready runs it", flush=True)

    def total(self):
        return took(self.clock() - self.started)

    def judge(self, what, faults, note=""):
        if faults:
            self.fail(what, faults)
        else:
            self.passed(what, note)


def progress_of(head, flags):
    """A keeper for Report that writes what passed, on which commit and with which flags."""

    def keep(report):
        os.makedirs(os.path.dirname(PROGRESS), exist_ok=True)
        with open(PROGRESS, "w") as file:
            carried = [what for what in report.resumed if what not in report.passes + report.failed]
            passed = list(dict.fromkeys(what for what in report.passes + carried if what not in report.failed))
            json.dump({"head": head, "flags": flags, "passed": passed}, file)

    return keep


def moved_since(before, head):
    """The code paths that differ between two commits; None where that is unknown or ready itself changed."""
    if not isinstance(before, str) or not re.fullmatch(r"[0-9a-f]{7,40}", before):
        return None
    status, output = run(["git", "diff", "--name-only", "--no-renames", "-z", before, head])
    paths = [path for path in output.split("\0") if path]
    if status != 0 or any(path.startswith("tools/ready/") for path in paths):
        return None
    return code_paths(paths)


def resumable(head, flags):
    """(what passed on this commit, what passed on another, the paths changed since, what to mind)."""
    try:
        with open(PROGRESS) as file:
            before = json.load(file)
    except (OSError, ValueError):
        return [], [], [], "no run before to resume: every check runs"
    if not isinstance(before, dict) or not isinstance(before.get("passed"), list):
        return [], [], [], "no run before to resume: every check runs"
    if before.get("flags") != flags:
        why = f"the run before had other flags ({' '.join(before.get('flags') or []) or 'none'}): every check runs"
        return [], [], [], why
    if before.get("head") == head:
        return before["passed"], [], [], ""
    was, moved = str(before.get("head"))[:7], moved_since(before.get("head"), head)
    if moved is None:
        return [], [], [], f"what changed since {was} is unknown, or is ready itself: every check runs"
    why = f"the run before was on {was}: a check that covers one of the {len(moved)} paths changed since runs again"
    return [], before["passed"], moved, why


def run_checks(report, paths, checks):
    """Each check the paths reach, in order; one that `waits` starts only when nothing failed."""
    for check in checks:
        reached = covered(check, paths)
        if not reached or report.done(check.name, check):
            continue
        if check.simulator and BASIC:
            report.spare(check.name)
            continue
        why = missing(check.needs)
        if why:
            report.leave(check.name, f"{why}: run {COMMAND} where it can")
            continue
        if check.waits and report.failed:
            report.fail(check.name, ["not started: fix what failed above first, it is cheaper"])
            continue
        if check.merges_first and not still_merges(report):
            report.fail(check.name, ["not started: the branch conflicts with the default branch"])
            continue
        env = None
        if check.tool:
            bin_dir, output = tool_path(check.tool)
            if not bin_dir:
                report.fail(check.name, [f"could not install {check.tool}", *output.splitlines()[-5:]])
                continue
            env = {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")}
        command = check.command + (
            [path for path in reached if os.path.exists(os.path.join(ROOT, path))] if check.on_paths else []
        )
        if check.on_paths and command == check.command:
            continue
        log = re.sub(r"[^a-z0-9]+", "-", check.name.lower()).strip("-") + ".log"
        report.step(check.name)
        status, output = run(command, log=log, env=env, limit=check.limit)
        report.judge(check.name, [*output.splitlines()[-15:], f"all of it: .build/ready/{log}"] if status != 0 else [])


def run_part(report, paths, custom, part):
    """`part` of the repo's checks: its own function of that name when it has one, else its CHECKS."""
    hook = getattr(custom, part, None)
    if callable(hook):
        hook(report, paths)
        return
    run_checks(report, paths, [check for check in getattr(custom, "CHECKS", []) if check.part == part])


def load_custom():
    """This repo's `custom/checks.py`, loaded once with the shared modules importable."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    if "custom_checks" in sys.modules:
        return sys.modules["custom_checks"]
    spec = importlib.util.spec_from_file_location("custom_checks", os.path.join(HERE, "custom", "checks.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["custom_checks"] = module
    spec.loader.exec_module(module)
    return module


def verdict(report):
    if report.failed:
        print(f"\nNot ready after {report.total()}: {', '.join(report.failed)}. Fix, push, and run {COMMAND} again.")
        return 1
    if report.left:
        print(
            f"\nAll this machine can run passed, in {report.total()}; not ready until "
            f"{COMMAND} runs where it can check: {', '.join(report.left)}."
        )
        return 2
    if BASIC:
        spared = f"; the full one also runs {', '.join(report.spared)}" if report.spared else ""
        print(f"\nEvery basic check passed, in {report.total()}{spared}.\nBasic ready.")
        return 0
    print(f"\nEvery check passed, in {report.total()}.\nReady.")
    return 0
