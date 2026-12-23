# Generated from nakedearth-maps/configs: edit there.
"""The ready runs going on this machine, one per pull request, in a file every tree shares."""

import contextlib
import datetime
import json
import os
import socket
import sys
import time

import core

try:
    import fcntl
except ImportError:
    fcntl = None

# 4486 in the home folder, so the runs of every tree (rikimaps, rikimaps-second) see it
FILE = os.environ.get("READY_RUNS") or os.path.join(os.path.expanduser("~"), ".ready", "runs.json")
# a run of another machine sharing the home folder is gone after this long unchanged
FOREIGN_STALE = 60 * 60


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def repo_of(url):
    """`owner/repo` from a remote's URL, whether https, ssh or a proxy's."""
    path = url.strip().rstrip("/").removesuffix(".git").replace(":", "/")
    parts = [part for part in path.split("/") if part]
    return "/".join(parts[-2:]) if len(parts) >= 2 else path


def key():
    """The pull request this tree's run is for: its repo and branch, as one PR is one branch."""
    url = core.git("remote", "get-url", "origin")
    return f"{repo_of(url) if url else os.path.basename(core.ROOT)}:{core.git('branch', '--show-current')}"


@contextlib.contextmanager
def locked():
    """The file's runs, read and written back under a lock no other run holds meanwhile."""
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + ".lock", "a") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(FILE) as file:
                runs = json.load(file)
        except (OSError, ValueError):
            runs = {}
        if not isinstance(runs, dict):
            runs = {}
        before = json.dumps(runs, sort_keys=True)
        yield runs
        if json.dumps(runs, sort_keys=True) != before:
            temporary = f"{FILE}.{os.getpid()}"
            with open(temporary, "w") as file:
                json.dump(runs, file, indent=2, sort_keys=True)
            os.replace(temporary, FILE)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True
    return True


def seconds_since(stamp, clock=None):
    try:
        then = datetime.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return float("inf")
    return (clock or time.time)() - then.timestamp()


def running(entry, host=None):
    """Whether a run the file names still runs: its process lives, or another machine's is fresh."""
    if not isinstance(entry, dict):
        return False
    if entry.get("host") == (host or socket.gethostname()):
        return isinstance(entry.get("pid"), int) and alive(entry["pid"])
    return seconds_since(entry.get("updated")) < FOREIGN_STALE


def described(name, entry):
    """A line naming a run: its PR, folder, step and how long since it last moved."""
    since = seconds_since(entry.get("updated"))
    ago = core.took(since) if since != float("inf") else "unknown"
    number = f" #{entry['pr']}" if entry.get("pr") else ""
    flags = " ".join(entry.get("flags") or []) or "whole run"
    return (
        f"{name}{number} ({flags}) in {entry.get('folder')}, pid {entry.get('pid')} on {entry.get('host')}:"
        f" step {entry.get('step') or 'starting'}, last {entry.get('last') or 'none yet'},"
        f" updated {entry.get('updated')} ({ago} ago)"
    )


class Run:
    """This process's entry in the file: claimed first, moved at each step, cleared at the end."""

    def __init__(self, name, flags):
        self.name, self.flags, self.claimed = name, flags, False

    def claim(self):
        """None when this run now holds its PR, else the entry of the run that holds it already."""
        with locked() as runs:
            entry = runs.get(self.name)
            if running(entry) and entry.get("pid") != os.getpid():
                return entry
            runs[self.name] = {
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "folder": core.ROOT,
                "flags": self.flags,
                "started": now(),
                "updated": now(),
                "step": "starting",
                "last": "",
                "pr": None,
            }
        self.claimed = True
        return None

    @staticmethod
    def ours(entry):
        return isinstance(entry, dict) and entry.get("pid") == os.getpid()

    def update(self, **fields):
        if not self.claimed:
            return
        with locked() as runs:
            entry = runs.get(self.name)
            if not self.ours(entry):
                return
            entry.update(fields, updated=now())

    def release(self):
        """The entry taken off, so the PR is free for the next run; another's is left alone."""
        if not self.claimed:
            return
        with locked() as runs:
            if self.ours(runs.get(self.name)):
                del runs[self.name]
        self.claimed = False

    def watch(self, step=None, last=None):
        """A Report's watcher: the step now running, or the verdict line that just ended one."""
        fields = {}
        if step is not None:
            fields["step"] = step
        if last is not None:
            fields["last"] = last
        self.update(**fields)


def listed():
    """`--runs`: every run going on, and those whose process is gone taken off."""
    with locked() as runs:
        for name in [name for name, entry in runs.items() if not running(entry)]:
            del runs[name]
        lines = [described(name, entry) for name, entry in sorted(runs.items())]
    print("\n".join(lines) if lines else f"No ready run going on ({FILE}).")
    return 0


def refused(name, entry):
    print(f"ready already runs for this pull request: {described(name, entry)}", file=sys.stderr)
    print(f"Wait for it to end, or stop pid {entry.get('pid')} if it is stuck, then run again.", file=sys.stderr)
    return 3
