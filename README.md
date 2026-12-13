# depsweep

[![CI](https://github.com/lorenzespinosa/depsweep/actions/workflows/ci.yml/badge.svg)](https://github.com/lorenzespinosa/depsweep/actions/workflows/ci.yml)

Update dependencies across local projects without guessing which projects passed their checks. Start with a dry run, then [read the sample output](#the-output) to see how to review a batch.

For npm and pnpm, depsweep tries updates within the declared version ranges in temporary Git worktrees. It runs the project's checks and can narrow a failing batch down to individual packages. For pip, it works in the project's virtual environment and uses `pip check`.

A passing check only covers what the project tests. Read the [limitations](#limitations) before applying changes. Nothing is pushed. Requires Python 3.11 or newer.

## Try the review checklist offline

From the checkout root, run this on a fictional report. No install or sweep needed.

    python examples/review_holds.py examples/held-report.json

It prints a Markdown checklist:

    ## storefront (npm, branch-left)
    ### exact pin
    - [ ] receipt-kit: 1.5.0 (unchanged)
    ### Reverted by bisection
    - [ ] cart-rules: 2.3.0 -> 2.4.0

    ## Skipped or failed repos (excluded from checklist)
    - warehouse (skipped): dirty worktree

Check whether `receipt-kit` still needs its pin. Test `cart-rules` 2.4.0 on
its own: the other update passed without it. Retry `warehouse` once its
worktree is clean. You can also [review your own saved report](#review-held-dependencies-offline).

## Quick start

Needs Python 3.11 or newer as `python3`, plus git. npm or pnpm only for the
repos you sweep.

    git clone https://github.com/lorenzespinosa/depsweep.git
    cd depsweep
    python3 -m venv .venv
    . .venv/bin/activate
    pip install .
    python -B smoke/run_smoke.py      # offline demo on a planted fixture tree
    depsweep .. --dry-run --max-depth 1   # plan for the repos next to this one, changes nothing

Install from this repository, not from PyPI: the `depsweep` name on PyPI
belongs to an unrelated project.

Sample output of a dry run over two Node.js repos (real run):

    [1/2] n8n-diff
    [2/2] n8n-lint
    repo      upgraded  majors              held  verify  state
    --------  --------  ------------------  ----  ------  -------
    n8n-diff  -         -                   -     -       dry-run
    n8n-lint  -         chalk 5.6.2->6.0.1  -     -       dry-run
    2 repo(s): 2 dry-run

For development:

    pip install -e ".[dev]"
    python -m pytest

## Everyday use

    depsweep ~/code --dry-run     # see what would happen, change nothing
    depsweep ~/code               # do the sweep
    depsweep ~/code --include "apps/*" --exclude "*legacy*"   # sweep a slice
    depsweep ~/code --jobs 8      # more repos in parallel
    depsweep ~/code --html out.html   # also write a self-contained HTML report

The repo also ships `skill/SKILL.md` and `AGENTS.md`: short operating notes
for running depsweep from another tool or script, including the safety rules.

The full option set:

    depsweep <root> [--dry-run] [--branch NAME] [--json] [--html PATH]
                      [--no-worktrees] [--max-depth N]
                      [--include PATTERN] [--exclude PATTERN] [--jobs N]

| Option | Meaning |
| --- | --- |
| `--dry-run` | Print what would happen. Touches nothing. |
| `--branch NAME` | Sweep branch name. Default `dep-sweep-YYYYMMDD`. |
| `--json` | Print a machine-readable report instead of the table. |
| `--html PATH` | Also write a single self-contained HTML report there: inline CSS, no scripts, no external assets, one file you can mail or archive. |
| `--no-worktrees` | Sweep each repo in place by switching branches in the repo itself, the pre-0.3.0 behaviour. |
| `--max-depth N` | Only scan N directory levels below the root. |
| `--include PATTERN` | Only sweep repos whose path relative to the root matches this glob. Repeatable. `*` also matches across `/`. |
| `--exclude PATTERN` | Skip matching repos. Repeatable, wins over `--include`. |
| `--jobs N` | How many repos to sweep in parallel. Default 4. The table keeps discovery order. |

## What counts as a repo

A directory under the root that has `.git` plus one of:

- `pnpm-lock.yaml` next to a `package.json`: swept with pnpm.
- `package.json`: swept with npm.
- `requirements.txt` or a PEP 621 `pyproject.toml` (a `[project]` table):
  swept with pip.

One manager per repo. A repo carrying markers for more than one is swept by
the first in the list above and the others are ignored for that pass.

### npm and pnpm repos

depsweep reads `npm outdated --json` or `pnpm outdated --format json`, then
upgrades the packages the package.json ranges already admit (caret and tilde
ranges, same major), one package at a time, on a new sweep branch. Exit code
1 from either command just means something is outdated; only missing or
invalid JSON counts as an error. Upgrades go through `npm install
pkg@version` or `pnpm add pkg@version`.

### pip repos

A pip sweep upgrades the environment, not tracked files. Ranges in
requirements stay as they are; the venv moves to the newest versions those
ranges admit.

- The venv: the project's own `.venv`, then `venv`. With neither, depsweep
  creates a scratch venv in a temp directory outside the repo and removes it
  afterwards.
- Wanted versions come from pip's own resolver, asked as
  `pip install --dry-run --ignore-installed --report`, so `~=`, `!=` and
  compound ranges keep pip's semantics. Only declared direct dependencies are
  touched, one at a time.
- `==` and `===` pins are held and reported, never upgraded. Direct URL
  requirements are held too.
- The gate is `pip check` in the venv. A failed gate puts the previously
  installed versions back, best effort, and the repo reports `reverted`.
- A successful sweep reports `applied` rather than `branch left`: no tracked
  file changed, so there is nothing to commit. The table shows a fresh
  install (scratch venv, nothing installed before) as `name new->1.4.0`.
- Worktrees do not apply here: pip sweeps always run in the repo itself,
  because the venv they upgrade lives there. A throwaway worktree would
  upgrade a copy of the venv and throw it away.

## Worktree isolation

By default each npm and pnpm repo is swept in a temporary git worktree on a
new sweep branch:

- The repo you point depsweep at never switches branches and never gets
  dirty. It stays exactly as it was, on the branch it was on.
- The sweep branch and its commit live in the repo's own refs, so they are
  there after the sweep: `git log dep-sweep-YYYYMMDD` shows the upgrade.
- The worktree is removed on every exit path, success, failure, or crash.
  Worktrees live in private temp directories, one per repo, so parallel
  sweeps cannot step on each other.
- If git cannot commit in the worktree (usually a missing `user.name` or
  `user.email`), nothing is kept and the repo reports an error saying so.
  With `--no-worktrees` the old behaviour applies: changes are left
  uncommitted in the repo on the sweep branch instead.

Use `--no-worktrees` to get the pre-0.3.0 behaviour: depsweep switches the
repo itself to the sweep branch and switches back on failure.

## When the gate fails: bisection

If the gate fails after a batch of upgrades, depsweep does not give up on
the whole batch. It bisects:

1. The batch is known to fail. Halves of it are applied, on their own, to a
   clean tree, and the gate runs again: a failing half becomes the suspect
   set, a passing half clears its packages.
2. A single suspect is then convicted only if it fails alone. With two or
   three packages in the batch this is one-by-one; with more, halving.
3. The culprit is reported as `reverted: NAME broke tests`, held back at its
   old version, and the rest of the batch is applied and gated once more to
   prove it. Only then does it land, with a commit message that names what
   was held back.
4. If no single package is guilty (an interaction, or a gate that was
   already red before the sweep), the whole batch is reverted and the reason
   says exactly that.

The cost is bounded: after the failing batch run, bisection spends at most
ceil(log2(N)) + 2 gate runs for N upgrades, then stops and reverts the whole
batch. Install failures are not bisected; the batch never fully applied, so
the failing install is named and the repo is put back.

Repos where bisection landed the rest are not failures: the run exits 0 and
the table shows `branch left` with the culprit named in the state column.
The `--json` report and the HTML report carry a `reverted` list per repo
with the held-back upgrades.

## The output

The human table has a fixed column order:

    repo | upgraded | majors | held | verify | state

`upgraded` shows each move as `name 1.2.3->1.4.0`. `majors` lists new major
versions depsweep found but did not install. `held` lists exact pins and
other ranges it will not touch, with the reason. `verify` names the gate that
ran (test, build, install, or pip check) and whether it passed. `state` says
how the repo ended: branch left, applied, reverted, skipped, clean, or error.

With `--json` the same fields come back as a report object, one entry per
repo plus its manager (`npm`, `pnpm`, `pip`) and its `reverted` list, ready
for scripts.

With `--html PATH` the same data lands in one self-contained HTML file:
summary table, per-repo detail, and the full upgrade lists. Inline CSS only,
no scripts, no external assets. A 50-repo sweep stays under 15KB, so the
report is cheap to keep next to a run log.

### Review held dependencies offline

From this checkout, turn a saved `--json` report into a Markdown checklist:

    python examples/review_holds.py report.json > review.md

Use `-` instead of the filename to read standard input. The script only reads
report data. It never scans repos, checks registries or installs packages.

Review `held` entries by repo and reason. Check whether a pin or range is
still needed. An unchanged or missing version is not a proposed upgrade.
For `branch-left` repos, investigate packages isolated by bisection separately.
Upgrades and majors are omitted. Skipped, errored and fully reverted repos
appear separately with their reasons, even when the checklist is empty.

## Safety rules

- Never pushes. depsweep only runs local git commands.
- Skips any repo with a dirty worktree, before doing anything else.
- Never commits to the branch you are on. npm and pnpm sweeps run in a
  temporary worktree on a new sweep branch; the repo you pointed at stays
  put, and the sweep branch is left in it when the gate passes. pip sweeps
  change the venv, never tracked files.
- Runs the repo's own `test` script to verify npm and pnpm repos. No test
  script means `build`. No build means a clean install must exit 0. For pip
  repos the gate is `pip check` in the venv.
- If verify fails, depsweep bisects for the single breaking package, holds
  it back, and lands the rest only after a passing confirming run. When no
  single package is guilty, the whole batch is reverted and the reason says
  so. pip failures restore the previously installed versions.
- Exact version pins are held and reported, never upgraded. For npm that is
  an exact version in package.json; for pip an `==` or `===` requirement.
- New major versions are listed, never installed.
- A pip repo whose venv directory is tracked by git is skipped: upgrading it
  would commit your environment.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The sweep ran. Skipped repos, and repos where bisection landed part of the batch, do not change this. |
| 1 | At least one repo failed the gate and was reverted, or errored. Also used when the HTML report could not be written. |
| 2 | Usage error, such as a bad root path, a missing `--html` directory, or a missing argument. |

## Roadmap

- Bisection for pip repos (a failing `pip check` currently reverts the whole
  batch there; the gate is rarely batch-shaped).
- yarn lockfile awareness.
- Poetry and pip-tools lockfile styles for pip repos.
- PEP 621 `optional-dependencies`, and following `-r` includes in
  requirements files.
- Treating 0.x minor bumps (0.1.0 to 0.2.0) as major for open ranges.
- Optional opening of one pull request per repo (off by default, never
  automatic).

## Limitations

- Python environment markers (`pkg>=1; python_version < "3.12"`) are not evaluated: the marker is dropped and the requirement is treated as unconditional. Use `--exclude` for requirements that must only apply on other platforms or Python versions.
- For pip repos, `majors` only shows a new major when the declared range itself admits it. depsweep asks pip's resolver what the range allows and does not look up the newest release on the index.
- No bisection for pip repos yet; a failing `pip check` restores the whole batch.
- The gate is only as good as each repo's own tests. A repo with no tests and no build is gated on a clean install alone.

## Related tools

Small command line tools by the same author, built the same way: offline
tests, plain reports, safe defaults.

- [n8n-lint](https://github.com/lorenzespinosa/n8n-lint): static checks for exported n8n workflow JSON, built for CI.
- [n8n-audit](https://github.com/lorenzespinosa/n8n-audit): scored health report for a folder of n8n workflows.
- [n8n-diff](https://github.com/lorenzespinosa/n8n-diff): what really changed between two n8n workflow exports.

## Support and contact

Built and maintained by Lorenz Leslie Espinosa, IT systems and automation
consultant. For help setting this up, a review of your automations, or
ongoing support, visit [lorenzespinosa.com](https://lorenzespinosa.com).
Please leave client names and confidential details out of a first message.

## License

MIT, see [LICENSE](LICENSE).
