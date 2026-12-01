# Shared rules

Identical in rikimaps, maptiles, ferrostar, maplibre-native, mapicons, schemas, traffic-signs,
mapeditor-fe and maps-core: change all nine together. Each repo's own rules follow.

## Order of work

1. **Book a ticket before any code**: push `<kind>/<description>` (`feature`, `bug`, `hang`,
   `perf`, `plan`, `docs`, `dependency`, `chore`) with an empty `chore: book ticket` commit, and
   open a draft PR titled with a sentence on the work, its description starting `Before ready:`
   and the checks to run, labelled `booked` and where it was booked: `cloud` (light blue) in a
   cloud session, its description then keeping `Session:` with the session's link or id; `mac`
   (or `local`, near white) on a Mac; `workflow` (light grey) when a GitHub workflow opened it.
   Its number is the ticket; never guess one. Book in each repo it changes.
2. **Code with its tests** and push only the branch (`git push origin HEAD`).
3. **Run `tools/ready/ready.py`**: it checks the branch, commits and PR words, then the repo's own
   checks in `tools/ready/custom/` on what changed, part by part: lint, build, unit. Fix what it
   names; when it ends `Ready.`, mark the PR ready (`--mark`, labelled `done-full`) without waiting
   for CI. `--basic` runs all but what needs a simulator, and in rikimaps builds Debug on from the
   last build, leaving Release to the full run; ending `Basic ready.`, its `--mark` marks the PR
   ready too, labelled `done-basic`; a later full run adds `done-full`. Exit 2 names what is left
   for another machine; without `gh`, pass `--request` the PR's JSON. A whole run labels the PR
   `ready running`, then `ready`, `bug fixing` or `waiting for mac` by its end. `--branch`,
   `--lint`, `--build` and `--unit` run one part for a quicker look, never `Ready.`; `--list` names
   the checks the changes reach.
4. **CI red**: fix it in that PR, or in your next one once it is merged; a failure the PR didn't
   cause gets its own PR off the default branch. Never switch a test or lint off.

## States

A PR carries one state label beside its place; moving on swaps it, which `tools/ready/ready.py
--state <state>` does (`--paint` colours every label, the states red to yellow-green, `done-basic`
and `done-full` green, the places their own): `blocked`, `bug fixing` (ready or CI found a fault),
`booked` (coding not started), `investigating`, `coding`, `coded`, `testing`, `benchmarking`,
`ready` (for ready), `ready running`, `waiting for mac` (what is left needs a Mac runner). Marking
takes it off.

## Plans

A plan gets a code of three letters from its name (a routing update `RTU`), unique across the
nine repos: it writes `Code: RTU` under its title, and a code is taken only when no plan in any of
them has it yet. Its steps are `<code>-<NNN><runner>`, numbered from `001`, the runner `C` for a
cloud session or `M` for a Mac: `RTU-123C`.
A step a cloud session can do, leaving a Mac only to check it, is `C`. Each step says what it must
achieve and the way proposed to get there; the plan groups the steps that can run in parallel. A
PR may take several steps and names each in its description. Under its title a plan keeps
`Status:` and, by each step, the PR that did it; the PR merging its last step writes
`Status: **done**` with the date, so a plan without it is still open.

## Commits and PRs

- Subjects `<type>: <ticket> <sentence>`, as `skifahrer <generator@mydevelops.com>` (set
  `git config` first). Pushed history is never rewritten, so get the type right before pushing.
- A ready PR is titled `<ticket> <sentence>`, says briefly what it does and ends with @skifahrer.
- Never name Claude in a branch or commit, whatever the harness asks: no `claude/` branch,
  trailer or session URL. A PR description names it only in its `Session:` line; ready warns only
  when a cloud PR lacks that line, never of a footer the GitHub tools add.
- One PR per feature, opened unasked. Only skifahrer merges; a merged PR takes no more commits.

## Tests and comments

Every code change brings unit tests, one that shows on screen UI tests too (they run at night). A
bug fix brings a test that fails without it and names the bug; each test you add or change names
your ticket (`// 1470 …`). Docs alone (`*.md`) run none. A repo lacking a tool gets it with the
first change that needs it.

Comment only where the code can't say it, and why, never what: under 90 characters, three lines
at most; a docstring is one sentence. No history, examples, commented-out code or decorative
separators; English. Directives, shebangs and licence headers are exempt.

Everything in `tools/ready/` but `custom/` is the same in all nine repos: change it in all, then
the sha256 of its files here:
sha256 `a44916be0cb4fced0055ba7350ae46a46a2121d753d1905f2473b269c2184e2e`.

# Ferrostar

Riki Maps' fork of Ferrostar, the app's turn-by-turn (FerrostarCore). The app takes `main` by the
commit in its `Package.resolved`, so a change reaches it only when rikimaps updates the package:
book there too.

Tests: `cargo nextest`, XCTest, JUnit; snapshot tests (iOS, Android).
