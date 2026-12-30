<!-- Generated from nakedearth-maps/configs: edit there. -->
# Workflow

The detail behind CLAUDE.md's shared rules, the same in all thirteen repos (rikimaps, maptiles,
ferrostar, maplibre-native, mapicons, schemas, traffic-signs, mapeditor-fe, maps-core, mapsons,
ui, ios, android) and rendered from configs with the rest of `tools/ready/` but `custom/`: edit it
there.

## Booking

- Branch `<kind>/<description>`, kind one of `feature`, `bug` (or `bugfix`), `hang`, `perf`,
  `plan`, `docs`, `dependency`, `chore`, `workflow`, `action`, pushed with an empty
  `chore: book ticket` commit.
- `workflow/` and `action/` hold only changes to GitHub workflows, actions and `.github/` scripts.
  Ready runs no lint, build or unit part for them, only their validation, all on Linux: actionlint
  on the workflows, the GitHub Actions schema on each `action.yml`, the scripts' tests. So a cloud
  session takes them to `Ready.`, and CI runs the pipeline itself.
- A draft PR titled with a sentence on the work; its description starts `Before ready:` and the
  checks to run. Its number is the ticket: never guess one. Book in each repo the work changes.
- Labels: `booked` and the place it was booked, one of:
  - `cloud` (light blue): a cloud session; the description keeps a `Session:` line with the
    session's link or id.
  - `mac` (near white), or `local`, the same: a Mac.
  - `workflow` (light grey): a GitHub workflow opened it.

## States

A PR carries one state label beside its place. `tools/ready/ready.py --state <state>` swaps it,
taking the one before off; `--paint` makes and colours every label in a repo. Each has a colour of
its own, like a traffic light: from red through orange and amber to yellow-green, never purple or
blue, and only the marks are full green:

| State | Meaning |
|---|---|
| `blocked` | waits on something outside the PR |
| `bug fixing` | ready or CI found a fault, being fixed |
| `booked` | booked, coding not started |
| `investigating` | finding out what is wrong or what to do |
| `coding` | the change and its tests are being written |
| `coded` | written, checks not yet run |
| `testing` | tests running |
| `benchmarking` | benchmarks running |
| `ready` | waiting for ready |
| `ready running` | ready is running |
| `waiting for mac` | what is left needs a Mac runner (left by a run off a Mac) |
| `waiting for ci` | a Mac ran all it can; CI or another machine runs the rest |

Marking takes the state off and adds the green `done-basic` or `done-full`. Work on the PR again
(`bug fixing`, `investigating`, `coding` or `coded`, by `--state` or a failed ready run) takes
both marks off and makes it a draft again, so nothing merges it half done; mark it again after a
new ready run.

## Handing over

An agent near its limit, or told to finish, commit and push so another can take over, leaves the
PR for taking instead of half-marking it:

1. Commit and push everything, red tests included, and keep the state label current.
2. Add a `Continuation:` paragraph to the description, before the `@skifahrer` line and with no
   blank line inside it: what is done, what is left, the next step, and anything half-made (a
   failing test, a check not yet run).
3. Run `tools/ready/ready.py --hand-over`: it labels the PR `take me` (near black, a flag beside
   the state), and refuses while the description has no `Continuation:` paragraph.

An agent taking it over finds it by the label (`gh api "repos/{owner}/{repo}/issues?labels=take%20me"`),
checks its branch out and runs `tools/ready/ready.py --take-over`: it takes `take me` off and shows
the `Continuation:` paragraph, which is where to start. A cloud session adds its own `Session:` line
beside the first; the place label stays where the PR was booked. It keeps the paragraph current
while it works and drops it once nothing is left; marking takes a forgotten `take me` off, and ready
warns while one is on.

## Other PRs

Agents work side by side, so each keeps an eye on the others' PRs: when it starts, before each
ready run, while it waits or is blocked, and at least every half hour of a long task.
`tools/ready/ready.py --others` lists the open PRs of the thirteen repos and configs with their state,
and for this repo how many of the branch's files each changes too. Look for:

- a PR that fixes what fails or blocks yours (a broken test, a check, a pin): wait for it, or build
  on its branch, instead of fixing the same thing twice;
- a PR changing the same files: merge the default branch in early, and say so in yours.

## Merging what unblocks

Only skifahrer merges, but for one case. When a PR fixes what blocks the others (as #4193 fixed
the tests that held three runners until it was merged), the agent that sees it merge it once it is
ready and labelled `done-full`, without waiting:

    tools/ready/ready.py --merge-unblocking 4193 --because "it fixes the unit tests #4190, #4192 and #4197 wait on"

It refuses a draft, a PR without `done-full`, one GitHub does not call mergeable, and an empty
reason; it merges, then comments on the PR `Merged automatically because …`. Then the blocked PRs
merge the default branch in and run ready again.

## Ready

`tools/ready/ready.py` checks the branch, its commits and the PR's words, then the repo's own checks
in `tools/ready/custom/` on what changed, part by part: lint, build, unit. Fix what it names. A
fault in the branch's checks (the title's ticket, the description, an unpushed commit) stops the
run before the parts, so it costs seconds, not the minutes of a lint or build.

- Before anything else a whole run tidies the repository on GitHub (`repository.py`), and what it may
  not do from this machine only warns, so a cloud session leaves it to a Mac's next run:
  - `master` is the default branch. A default `main` is renamed to it, or merged into the `master`
    there is, which then becomes the default; it waits while a workflow names `main` alone. A `main`
    beside a default `master` is deleted once `master` holds all of it.
  - A branch whose pull request was merged is deleted, if its tip is what was merged or lies in the
    default branch. One with later commits stays, as does the head or base of an open pull request,
    the branch checked out, `pin/` branches and maplibre-native's `upstream` ones.
- Then it fetches the default branch and stops on a merge conflict with it, naming the
  files; it asks again before the lint, build and unit parts, in case it moved meanwhile, and
  before a long check that asks (`merges_first`, or `core.still_merges` in a repo's own part:
  rikimaps' Release build, after the clean build's minutes). Merge
  `origin/<default>` in (never rebase), fix, push and run again.
- Commits a merge brings from a history sharing nothing with the default branch (another
  repository's files moved with their history) keep their authors and words, unchecked.
- After each of those merge checks it reads the free disk: a full run on a Mac outside CI stops
  under 15 GB free, since a full disk fails the clean or Release build midway. Free old `.build`
  trees, DerivedData and simulators, then run again. Under 20 GB free such a run goes on but
  warns: tell the user to start freeing disk before it stops. `--basic`, Linux and CI need no
  minimum and get no warning, since CI runners have less disk still.
- Riki Maps and NakedEarth run one map engine, one app-core and one map style, which configs'
  `versions.json` names. An app lists where it writes them in `tools/ready/custom/versions.json`.
  A branch that moves one to anything else fails; one that moves none is only told what is behind;
  where configs cannot be asked, ready says that nothing was compared, and a branch that moves one
  waits. So a move starts in configs, then one pull request per app. No version is tagged while
  `tools/ready/versions.py --release` fails.
- In `app-ui`, `app-ios` and `app-android` ready fails what a branch adds that belongs in app-core
  (`belongs.py`), measured against the default branch, file by file: an app's file that needs
  nothing of the platform (new, or grown), map maths, coordinates worked out, a format read or
  written, a map layer judged, a core type extended. Move it to app-core (a screen's words and order
  to app-ui) and then the pin. What was there before may only shrink: `tools/ready/belongs.py` lists
  it. A piece no core can hold is kept by `{path: why}` in `tools/ready/custom/core_stays.json` and a
  line `Stays out of app-core <path>: <why>` in the pull request. It reads code, not meaning: a rule
  written some other way is still the author's to move.
- Every CLAUDE.md git tracks stays under 180 lines, since each agent reads it whole: a longer one
  fails the branch part. Move detail to this file, a skill or a doc, and keep the rule a line.
- One run per pull request, whichever tree it starts in: first of all a run claims its PR (repo
  and branch) in `~/.ready/runs.json`, the file every tree on the machine shares (`READY_RUNS`
  names another), under a lock so runs started at once never both win. Its entry keeps the
  folder, pid, flags, the step now running, the last verdict line and when it last moved; the run
  takes it off as it ends, however it ends. A run started meanwhile for the same PR stops at once
  with exit 3, naming the one running: wait for it, or stop it if it is stuck. An entry whose
  process is gone counts for nothing and is taken over. `--runs` lists the runs going on.
- Watch a run instead of waiting on it blind: start it in the background and look every minute
  that it is still alive (`ps`) and still moving, its output or the newest log in `.build/ready/`
  growing. A step ready says takes long (a build) may be quiet for minutes while its log grows; one
  whose process and log have both stood still for five minutes is stuck: stop it, find out why
  from its log, fix that, and run again. Never leave a stuck run to its limit.
- Each check is numbered as it ends, and a whole run keeps what passed in
  `.build/ready/progress.json` as it goes. `--resume` (with the same `--basic` or `--docs`) skips
  the checks of the parts that passed, so a broken or stopped run goes on from where it broke; the
  branch's checks and the merges run again, being quick and changed by a fix. After a new commit
  it skips only a check that covers none of the paths changed since; one that does not say what it
  covers runs again, and all do once `tools/ready/` changed.
- Ends `Ready.`: mark the PR ready with `--mark`, labelled `done-full`, without waiting for CI.
- `--basic` runs all but what needs a simulator (in rikimaps it builds Debug on from the last
  build, leaving Release to the full run). Ending `Basic ready.`, its `--mark` marks the PR ready
  too, labelled `done-basic`; a later full run adds `done-full`.
- `--docs` is the run for a branch that changes Markdown alone: the branch part, then a fault for
  any other file it changed, loading none of the repo's checks. Ending `Ready.`, its `--mark`
  labels the PR `done-full`, since docs have nothing more to run. Without it a run finds docs
  alone too and skips the parts.
- Exit 2 names what is left for another machine. Without `gh`, pass `--request` the PR's JSON.
- A whole run labels the PR `ready running`, then `ready`, `bug fixing` or, with checks left,
  `waiting for mac` off a Mac and `waiting for ci` on one. A marked PR that passes keeps no state.
- `--branch`, `--lint`, `--build` and `--unit` run one part for a quicker look, never `Ready.`;
  `--list` names the checks the changes reach.
- It warns, without stopping, when a cloud PR lacks its `Session:` line, a PR carries two states,
  or a Mac's PR waits for a Mac.

## Tests

A crash fix or a new feature is tested at its edges, not only on the path it fixes or adds:

- The crash itself: the exact input that crashed, in a test that fails without the fix.
- Boundaries: empty, one and many; nil; zero, negative, the smallest and largest values, NaN and
  infinity; a coordinate on the antimeridian or a pole; the first and last zoom.
- Bad input: truncated, corrupt or missing files, tiles, rows and JSON; an empty, a very long and
  a non-ASCII string.
- Failures: each error it throws or returns, a platform's `unsupported`, a network or sync failure.
- Order and repetition: called twice, out of order, cancelled, or from two threads at once where
  its state is shared.
- Each platform it builds for, where their code differs.

A rule with many inputs gets a table of cases, one row each, so a missing edge shows.

## Plans

- A new plan goes in configs' `plans/<app>/`, not in a repo: start from `plans/_template.md`,
  follow `standards/plans.md` and change it by a `plan/` PR there.
- A plan's code is three letters from its name (a routing update `RTU`), unique across the thirteen
  repos: it writes `Code: RTU` under its title, taken only when no plan in any repo has it.
- Steps are `<code>-<NNN><runner>`, numbered from `001`, runner `C` for a cloud session or `M` for
  a Mac: `RTU-123C`. A step a cloud session can do, leaving a Mac only to check it, is `C`.
- Each step says what it must achieve and the way proposed to get there; the plan groups the steps
  that can run in parallel.
- A PR may take several steps and names each in its description.
- Under its title a plan keeps `Status:`, and by each step the PR that did it. The PR merging the
  last step writes `Status: **done**` with the date; a plan without it is still open.
