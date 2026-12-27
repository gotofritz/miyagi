# AGENTS.md

Read these first. They apply here, and frip manages them: don't edit them in this
repository.

@.agents/rules/common.md
@.agents/rules/tdd.md
@.agents/rules/openspec.md
@.agents/rules/python.md

## Read First

- `README.md` — project overview
- The Architecture section below
- Not by default, because they are long. Read only what your change touches:
  - `openspec/specs/<capability>/spec.md` — `openspec list --specs` names them
  - `docs/user-guide.md` — find the section with `grep -n '^#' docs/user-guide.md`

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

## Scenarios and tests

A test names the scenario it covers in a comment, the convention proposed in
[OpenSpec#900](https://github.com/Fission-AI/OpenSpec/issues/900):

```python
# @openspec practice-log#run-logged
def test_completed_run_is_logged(...) -> None:
```

- A reference is `<capability>#<scenario>`, each part slugified (lower case, every
  run of other characters one hyphen). When two requirements of a capability share
  a scenario name, use `<capability>#<requirement>#<scenario>`.
- One reference on a line; a test may have several.
- `make scenarios` (part of `make qa`) fails on a scenario with no test, for which
  it prints the comment to add, and on a reference that matches no scenario or
  more than one.
- It does not check `openspec/changes/`. Add the references in the pull request
  that archives the change.

## Releases

The version in `pyproject.toml` is the only one. Never edit it by hand: `make
release` runs `cz bump` on a new branch, with the `CHANGELOG.md` section, for a PR.
When that merges, CI tags `v<version>` and publishes the GitHub release.

## Only here

- Coverage must be at least 95% (`make test-cov`, part of `make qa`).
- A PR that changes what a user sees or does (a command, an option, a default, a
  page, the kata format) updates `docs/user-guide.md`.
- `cz check` runs on commit messages and PR titles. It checks the format only.
- `make setup` installs the pre-commit hooks, which run `make qa` on Python changes.
- frip manages `mk/`, `infra/` except `main.tf` and `imports.tf`, and the workflows
  `audit-python.yml`, `pr-title.yml` and `terraform.yml`: don't edit them here. This
  repository's own make targets go in `Makefile`.
- The repository's settings are in `infra/main.tf` (Terraform): change them there, not
  on GitHub. A PR that touches it gets a plan, and the merge to `main` applies it.
