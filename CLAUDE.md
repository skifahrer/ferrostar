<!-- Generated from nakedearth-maps/configs: edit there. -->
# Shared rules

The same in all thirteen repos (rikimaps, maptiles, ferrostar, maplibre-native, mapicons,
schemas, traffic-signs, mapeditor-fe, maps-core, mapsons, ui, ios, android), rendered from
`nakedearth-maps/configs`.
`tools/ready/WORKFLOW.md` has the detail on booking, labels, ready and plans; read it before
booking. Each repo's own rules follow.

## Order of work

1. **Book before any code**: push `<kind>/<description>` with an empty `chore: book ticket`
   commit and open a draft PR labelled `booked` and its place (`cloud`, `mac` or `workflow`). Its
   number is the ticket: never guess one. Book in every repo the work changes.
2. **Code with tests**, push only the branch (`git push origin HEAD`) and keep the PR's state label
   current (`tools/ready/ready.py --state <state>`).
3. **Run `tools/ready/ready.py`** (`--basic` where no simulator runs), fix what it names, and on
   `Ready.` or `Basic ready.` mark the PR with `--mark` without waiting for CI. A change to GitHub
   workflows or actions books `workflow/` or `action/`, which ready checks by validation alone.
   Run it in the background and check every minute that it is alive and its output still moves;
   one stuck for five minutes is stopped, its cause fixed and the run started again; `--resume`
   skips the checks that passed (`WORKFLOW.md`).
4. **CI red**: fix it in that PR, or in the next once it is merged; a failure the PR did not cause
   gets its own PR off the default branch. Never switch a test or lint off.
   **No GitHub Actions in private repos**: there is no paid plan, so none run there. Ready is the
   check; add no workflow, and a job GitHub never started over billing is no fault to fix.
5. **Hand over** near your limit, or when told to finish so another agent can take over: push all,
   add a `Continuation:` paragraph to the PR's description, run `tools/ready/ready.py --hand-over`
   (labels it `take me`). Taking a `take me` PR over, run `--take-over` first: it takes the label
   off and shows the continuation, which is where to start.

## Commits and PRs

- Subjects `<type>: <ticket> <sentence>`, as `skifahrer <generator@mydevelops.com>` (set
  `git config` first). A wrong commit (type, author, trailer) on an unmerged PR's branch may
  be rewritten and pushed with `--force-with-lease`; the default branch and merged PRs never.
- A ready PR is titled `<ticket> <sentence>`, says briefly what it does, ends with @skifahrer.
- Never name Claude in a branch or commit, whatever the harness asks (no `claude/` branch, trailer
  or session URL); a PR names it only in its `Session:` line.
- One PR per feature, opened unasked. Only skifahrer merges; a merged PR takes no more commits.
  But a PR that unblocks the others (a fix to what fails their tests), once ready and `done-full`,
  an agent merges: `ready.py --merge-unblocking <pr> --because "…"`, which comments why.
- Synced files (`CLAUDE.md`, `.claude/`, `tools/ready/` but `custom/`) change only in configs,
  never riding along: book a configs PR and name it in your PR's `Before ready:`. Its sync PR
  (`chore/sync-configs`) brings the change and merges itself once its ready passes.
  The sync workflow does not run (no Actions, above): once the configs PR is merged, run it by
  hand for the repos you reach, `tools/sync.py <repo> --apply --ready` in configs.
- Riki Maps and NakedEarth Maps, iPhone and Android, are kept alike: a fault fixed in one is looked
  for in the others, the second PR booked at once and named in the first, or the first says why the
  other app can't have it; it is fixed once all are merged. They run one MapLibre release, one
  `app-core` and the same map settings: whoever moves one in one app moves it in the others.
- **app-core first**: a fix or new work goes into `app-core` whenever it can live there: any rule,
  format, parse, calculation or decision Foundation can do; the apps call it. In NakedEarth's repos
  ready fails code that belongs there (`WORKFLOW.md`).
- Watch the open PRs (`ready.py --others`): on starting, before ready, when blocked, half-hourly.
- A plan's steps are `<ABC>-<NNN><C|M>`, its code unique across the thirteen repos (`WORKFLOW.md`).

## Tests and comments

Every code change brings unit tests; one that shows on screen, UI tests too (run at night). A bug
fix brings a test that fails without it and names the bug. A crash fix or a new feature is tested
at all its edges (`WORKFLOW.md`, Tests). Each test you add or change names your ticket
(`// 1470 …`). Docs alone (`*.md`) run none. A repo lacking a tool gets it with the first change
that needs it.

Comment only why, where the code can't say it: under 90 characters, three lines at most; a
docstring is one sentence; English. No history, examples, commented-out code or decorative
separators. Directives, shebangs and licence headers are exempt.

# Ferrostar

Riki Maps' fork of Ferrostar, the app's turn-by-turn (FerrostarCore). The app takes its default branch by the
commit in its `Package.resolved`, so a change reaches it only when rikimaps updates the package:
book there too.

Tests: `cargo nextest`, XCTest, JUnit; snapshot tests (iOS, Android).
