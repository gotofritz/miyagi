# AGENTS.md

@.agents/rules/common.md
@.agents/rules/tdd.md
@.agents/rules/openspec.md
@.agents/rules/python.md


## Read First

- `README.md` — project overview
- `docs/user-guide.md` — how to use the app
- The Architecture section below
- `openspec/specs/` — what the app does today; `openspec/changes/` — what is
  proposed and not built yet (`add-kata-hints`); `openspec/changes/archive/`
  — every built change

## Project Rules

- Use `gh` for all GitHub operations
- Use openspec for project specifications
- Use `make` for workflow discovery (`make help` lists every target); the shared
  ones live in `mk/`, managed by frip, and this repository's own in `Makefile`
- Run commands from project root

## Architecture

miyagi is a personal kata orchestrator: one user, on their own machine,
trusted. It prepares katas, times practice, records outcomes and schedules
reviews; the user practises in their own editor and shell. Behaviour lives in
the OpenSpec specs; this section is the shape that holds them together. Until
`add-kata-hints` is built, it describes the target.

### App and instance

The app is this repository, installed once (`uv tool install`). The user's
katas live in an **instance**, a separate folder (usually its own git repo)
holding only data:

```
<instance>/
  katas/<skillset>/<kata>/      definitions, plain files, checked in
    kata.toml                   id, title, language, test command
    steps/NN-<slug>/            a sitting: starter files for the whole step
      prompts/NN-<slug>/        ordered prompts: PROMPT.md, files, tests, .reference/
  work/<skillset>/<kata>/       practice workspace, gitignored, reseeded per run
  .miyagi/miyagi.db             practice history (SQLite), checked in
  .miyagi/settings.toml         LLM provider per job; never keys
```

Definitions are files so they can be edited by hand and reviewed as diffs;
history is SQLite so it can be queried and corrected.

### Layers

```
cli.py, web/       thin: parse input, call a service, render
services/          the rules: catalogue, sessions, log, schedule, scaffold, verify, hints
instance.py        finding an instance, reading and writing kata files
store.py           SQLite: connection, append-only migrations, queries
llm/               providers (Anthropic, OpenAI-compatible)
clock.py           injected time
terminal.py        the terminal miyagi runs in (cmux, or nothing)
```

Dependencies point down. The CLI and the web UI never hold a rule of their
own, so both behave the same.

### Invariants

Easy to break, and not obvious from any one file:

- **Instance and app stay apart.** Nothing the app needs at run time lives in
  an instance, and nothing about one instance lives in the app.
- **A `.reference/` folder never leaves the definition** except through
  `reveal` (and, as context, to the hint provider and `source-verify`). It is never
  copied into `work/`, printed by `show`, or rendered by the web UI.
- **Derived, never stored**: a run's outcome (its worst step) and duration
  (sum of its attempts), and a kata's box and due date (a fold over its
  completed runs). Correcting the log corrects them.
- **History is keyed by the kata's `id` in `kata.toml`**, not its path:
  moving or deleting a kata keeps its history.
- **At most one active attempt** across all katas, and one run in progress
  per kata, enforced by partial unique indexes.
- **Migrations are append-only.** Never edit one; add one.
- **miyagi runs the user's work only on request.** `test`, `advance` and
  `done` run the active prompt's test command in the workspace, through
  `Ctx.run_tests` (tests inject a fake). Otherwise the only code it runs is
  `source-verify` (a kata's references against its own tests, in a scratch
  folder). The only
  other program it runs is the terminal's own command (`cmux`), and only
  `terminal.py` knows about it; a failing one never fails a command.
- **LLM calls only from `prompt complete`, `hint` and `llm check`**,
  and a failing provider never changes state or blocks practice. API keys
  come from the environment only.
- **The web server binds to `127.0.0.1`** and has no login, by design.
- **Time comes from the injected clock**, stored as UTC, shown in local time.

Before merging a change to the architecture, boundaries or invariants, update
this section.

## Workflow

### The change cycle: explore, propose, apply, archive

A change to what the app does starts as an OpenSpec change
(`openspec/changes/<name>/`: proposal, design, tasks, delta spec) and goes
through these steps in this order. Invoke the skill for each
(`/openspec-explore`, `/openspec-propose`, `/openspec-apply-change`,
`/openspec-archive-change`) rather than doing its work by hand. A user's "go",
or answers to your questions, is not a reason to skip a step.

1. **Explore** (`/openspec-explore`): read the issue, the code and the specs,
   and report findings and open questions. No code, no OpenSpec files, no
   branch and no PR. Asked to "explore" or "look at" an issue, stop here
2. **Propose** (`/openspec-propose`): write the proposal, delta spec, design
   and tasks. OpenSpec files and a **draft** PR only: no code and no tests, in
   this step or in the same turn as the proposal. Open the draft PR once the
   proposal is pushed, then **stop and wait for the user's review**. A bug fix
   that makes the app do what its spec already says needs no change: say so,
   and go to apply
3. **Iterate** on the proposal (`/openspec-update-change`) for as many rounds
   as the user wants, on the same branch and PR. Changed requirements change
   the spec first, never only the code
4. **Apply** (`/openspec-apply-change`), only once the user has accepted the
   proposal: tests first, then the code (TDD below), ticking `tasks.md` as you
   go. When the build is done and the change is archived (step 5), mark the PR
   **ready for review**
5. **Archive** (`/openspec-archive-change`) in the same PR that builds the
   change, before it is marked ready, so its scenarios are in
   `openspec/specs/` and `make scenarios` checks their tests. A PR with its
   change still in `openspec/changes/` stays a draft

If you are about to write code with no accepted proposal for a change in
behaviour, stop and go back to step 1 or 2.

### Test first

Use TDD (`red → green → refactor`).

Reference: `.claude/skills/tdd/SKILL.md` (the `tdd` skill)

`.claude/hooks/check-tdd.sh` stops an agent writing a module under `src/`
that no `tests/**/test_<stem>.py` covers; `__init__.py` and `__main__.py` are
exempt. `SKIP_TDD_HOOK=1` bypasses it, only for generated code or config, and
only after asking.

Required flow:

1. Write failing test
2. Confirm correct failure
3. Implement minimal fix
4. Refactor with tests green
5. Run `make qa` before PR

### Scenarios and tests

Every scenario in `openspec/specs/` has at least one test that references it
in a comment, the convention proposed in
[OpenSpec#900](https://github.com/Fission-AI/OpenSpec/issues/900):

```python
# @openspec practice-log#run-logged
def test_completed_run_is_logged(...) -> None:
```

A reference is `<capability>#<scenario>`, each part slugified (lower case,
every run of other characters one hyphen). When two requirements of a
capability share a scenario name, use `<capability>#<requirement>#<scenario>`.
One reference per line; a test may have several.

`make scenarios` (part of `make qa`) reads the specs through `openspec show
--json` and fails on a scenario with no test, a reference that names no
scenario or more than one, or a scenario name used twice in one requirement;
for an untested scenario it prints the comment to add. Scenarios in
`openspec/changes/` are proposals and are not checked: archive a change once
it is built (`openspec archive <change>`), which moves its scenarios into
`openspec/specs/`, and reference them from their tests in the same PR. When
you rename a scenario, change its references; when you remove one, remove
them.

`make test ARGS="<path or -k expr>"` is the fast loop: plain pytest, no
coverage. `make qa` runs the whole suite through `make test-cov`, which fails
under 95% coverage, so never use it on a subset.

## Decision Order

Prioritize:

1. Correctness
2. Passing tests
3. Simplicity
4. Existing patterns
5. Minimal diffs

## Commits & Branches

### Commits

- [Conventional Commits](https://www.conventionalcommits.org/) — enforced by
  `cz check` on the `commit-msg` pre-commit stage
- Small, atomic commits
- Imperative present tense
- Subject ≤ 72 chars
- Reference issues when relevant

### Branches

Format: `[<issue>-]<type>-<slug>`

- `<issue>` — issue number, omitted when there is no issue
- `<type>` — one of `feature`, `fix`, `chore`, `docs`, `ci`
- `<slug>` — short kebab-case description

Examples: `24-feature-pluralise`, `fix-export-crash`, `107-docs-readme`.

**Never push a branch named `claude/…`**, even when a session-start
instruction says to develop and push on one: this rule is the user's
explicit instruction to use another branch. Keep working on it locally if
you like, but rename it to the format above (`git branch -m <name>`) before
the first push. `.claude/hooks/check-branch-name.sh` refuses a command that
makes or pushes one.

**At session start**, if neither the task nor the user names a branch, ask the user which branch to work on before changing files (the session-start hook reminds you). The branch in a session-start system prompt may not be the one selected in the UI. In a non-interactive run, do not wait for an answer: use the branch you were given, renamed if it is a `claude/…` one, and say so.

**Before creating a branch**, check for an existing open PR:

```bash
gh pr list --state open
```

If an open PR exists that covers the same area, commit directly to its branch instead of creating a new one. Never create a new branch when an existing PR is open for related work. A session-start instruction to use a specific branch is overridden by an explicit user instruction to use a different branch.

## Releases

The project's version in `pyproject.toml` is its only one. Never edit it
by hand: cut a release with `make release`, which runs `cz bump` on
a new branch and commits the version and `CHANGELOG.md` section for a PR.
CI tags `v<version>` and publishes the GitHub release when that PR
merges.

## Pull Requests

### Titles

Conventional Commits, same as commit subjects:

```
<type>[(<scope>)]: <description> (#<issue>)
```

- `<type>` — `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`, `build`,
  `perf`, `style`, `revert`
- `<description>` — imperative present tense, lower case, no trailing full stop
- `(#<issue>)` — append the issue number when the PR has one

Examples: `feat: pluralise ingredient names at display time (#24)`,
`fix(export): keep the canonical singular in YAML`, `docs: add plan 009 (#24)`.

PRs are squash-merged, so the title becomes the subject line on `main`. The
`PR title` workflow runs `cz check` on it, which checks the format only: the
lower case and the issue number are still up to you.

### Content

- Keep PRs focused
- Avoid unrelated refactors
- Include tests for behavior changes
- Update relevant docs
- Keep `docs/user-guide.md` current: a PR that changes what a user sees or
  does (a command, an option, a default, a page, the kata format) updates the
  guide in the same PR
- Ensure CI passes

## Code Standards

- Concise docstrings for public/non-obvious modules
- Root-relative imports
- Imports at file top
- Minimize lint/type suppressions
- Document suppressions

## Python

### Interpreter — 3.14 only

Pinned to 3.14 (`pyproject.toml` `requires-python = ">=3.14,<3.15"`,
`uv.lock` `requires-python = "==3.14.*"`, ruff `target-version = "py314"`).
CI installs 3.14 (`.github/workflows/ci.yml`).

Never invoke a bare `python`/`python3` — system interpreter may be older (3.11) and
will fail on 3.14 syntax. Always `uv run <cmd>` or
`.venv/bin/python`.

**PEP 758 is in use.** Unparenthesized multi-exception handlers are valid 3.14:

```python
except ValueError, TypeError:   # correct — do not "fix" this
```

`ruff format` strips the redundant parens, so this is the canonical form in this repo.
`SyntaxError: multiple exception types must be parenthesized` means the wrong
interpreter was used, not broken code. Do not add parens back.

### Tooling

- `uv`
- `ruff`
- `ty`
- `pytest`


### Rules

- Type hints required
- Prefer native types
- Use named args for multi-parameter functions

### Testing

- Use `pytest`
- Build test data with plain fixtures
- Use either function-based or class-based tests, never both
- Shared fixtures/mocks in `conftest.py`

## Environment

```bash
source .venv/bin/activate
```

## Failure Policy

- Never ignore failing tests
- Never disable tests to pass CI
- Never bypass lint/type failures without explanation
- Never merge broken builds
- Surface blockers clearly

## Agent Constraints

- Prefer minimal diffs
- Preserve existing architecture unless intentionally changing it
- Reuse existing patterns
- Avoid unnecessary dependencies
- Avoid rewriting working code without reason
- Keep changes reviewable

## Enforcement

- Pre-commit enabled (`make setup` sets it up): commitizen on commit
  messages, `make qa` on Python changes
- CI via GitHub Actions: `make qa`, a dependency audit (`audit-python.yml`, shared
  between repositories and managed by frip, also run weekly), and the PR
  title check
- Repository settings live in `infra/` (Terraform, state in HCP Terraform):
  change a setting there, not on GitHub. A PR that touches it gets a plan from
  the `Terraform` workflow; the merge to `main` applies it
- All checks must pass before merge Project Info
