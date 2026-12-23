---
name: cloud-session
description: "Working without a Mac (a Linux cloud session) — what ready still checks, what waits for another machine, how the PR says so, and where the repo's own list of checks is"
---
<!-- Generated from nakedearth-maps/configs: edit there. -->

# Working without a Mac

A cloud session is Linux: no Xcode and no simulator. The order in CLAUDE.md still holds; what
cannot run is said out loud, never skipped silently.

- Run `tools/ready/ready.py` as ever. Its last lines name what is left for another machine
  (exit 2); without `gh`, pass `--request <file>`, the PR's JSON from the GitHub tools
  (`tools/ready/WORKFLOW.md`, Ready).
- In the PR's description list what ran here, and put what is still to run in its
  `Before ready:` line. Mark it only on `Ready.` or `Basic ready.`.
- Write the tests this machine cannot run all the same; they run where they can.
- What this repo can and cannot check here, and how to make up for it, is in `REPO.md` beside
  this file, where the folder has one.
