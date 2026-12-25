# Miyagi

[![CI](https://github.com/gotofritz/miyagi/actions/workflows/ci.yml/badge.svg)](https://github.com/gotofritz/miyagi/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/gotofritz/miyagi/badges/coverage.json)](https://github.com/gotofritz/miyagi/actions/workflows/ci.yml)
[![License: 0BSD](https://img.shields.io/badge/license-0BSD-green.svg)](LICENSE.md)

A personal organiser of programming katas

**New here? Read the [user guide](docs/user-guide.md).**

---

## Why

With so much happening in the tech landscape, engineers often find themselves focusing on certain tech areas because of project requirements, and neglecting others. Katas is an attempt at keeping skills across the board fresh by regularly practicing focused short tasks across many areas.

---

## Usage

miyagi prepares katas, times your practice, records how it went and tells
you what to practise next. You practise in your own editor and shell; miyagi
never runs your work.

Install it once with `make install`, from a clone of this repository.

### Instances and katas

Your katas live in an **instance**, a folder of its own (make it a git repo):

```bash
miyagi init my-katas && cd my-katas
miyagi new python/fizzbuzz --language python --test-command pytest \
  --description "Classic warm-up"
miyagi step add python/fizzbuzz evaluate      # or --at 1 for a position
miyagi step mv python/fizzbuzz 2 1            # renumbers the others
miyagi step rm python/fizzbuzz 2              # a kata keeps at least one step
miyagi source-check                           # report broken definitions
miyagi list [skillset]                        # katas, practice and schedule
miyagi show python/fizzbuzz
miyagi mv python/fizzbuzz rust/fizzbuzz       # history follows the kata's id
miyagi rm rust/fizzbuzz [--yes]               # history is kept
```

Commands find the instance from `--root`, then `MIYAGI_ROOT`, then the
nearest folder holding `.miyagi/`.

A kata is plain files, editable by hand:

```
katas/<skillset>/<kata>/
  kata.toml                  id, title, description, language, test_command
  steps/01-parse/            a step: starter files for the whole step, and
    prompts/01-plain/          per prompt its PROMPT.md, tests and a hidden
    prompts/02-mod/            .reference/ implementation
work/<skillset>/<kata>/      where you practise (gitignored)
.miyagi/miyagi.db            practice history (SQLite)
.miyagi/settings.toml        which LLM provider does which job (never keys)
```

A kata is meant for about 20 to 30 minutes of prompts, coding and tests.
Split a bigger one into steps, each a sitting of that size; within a step,
the prompts come one after another, each building on your work so far.
Or keep one big step and stop when your timebox runs out: `park` keeps your
place.

Names are lower-case kebab-case; when you create something, miyagi makes
one from whatever you type (`Fizz Buzz` becomes `fizz-buzz`). Do not change a kata's `id`: its history
is keyed by it.

### Writing prompts with an LLM

You write what matters, the solution and what the prompt should ask; an LLM
writes the tests, the finished `PROMPT.md` and the stubs the practiser starts
from:

```bash
miyagi prompt add python/concurrency 1 thread-local   # or `prompt add thread-local` inside the step
# write .reference/thread_local.py and rough bullet points in PROMPT.md
miyagi prompt complete python/concurrency 1 2         # or `prompt complete 2` inside the step
miyagi source-verify python/concurrency [--timeout 120]      # every prompt's tests against its reference
```

`prompt add` makes `prompts/NN-<slug>/` with placeholders: `PROMPT.md`, an
implementation file named after the slug (`thread_local.py`) and the same
name under `.reference/`. Each prompt has its own files; if one builds on an
earlier prompt's code, copy that code into its reference yourself.

`prompt complete` refuses while the placeholders are unchanged. It asks the
`complete` provider four small questions in turn, so a slow local model stays
within its timeout: a brief condensed from the kata's title, language and test
command, the step's starter files, every earlier prompt (its `PROMPT.md`,
tests and reference) and this prompt's notes and reference; then, from the
brief, a stub of each reference file (the same functions and signatures, empty
bodies, a comment saying what each should do; for Python miyagi builds these
itself with `ast`, keeping your docstrings, and skips the question); then the tests; then the
finished `PROMPT.md`, which never sees the reference. Your notes
are kept in `.reference/NOTES.md`; running `complete` again starts from them.
For a Python kata tested with `pytest`, miyagi writes `test_structure.py`
itself instead of asking for tests (`--tests` asks too): the same signatures,
and the imported names this prompt newly uses (say `ThreadPoolExecutor`) used
in a function. `--output` adds a test comparing what the script prints.

Then it checks the result in a scratch folder: the tests must pass with your
reference (if not, the output is shown; nothing is asked again) and should
fail with the stubs (if not, you get a warning: the tests do not need the
solution). Those checks and `source-verify` run the kata's own tests against
its own references. Your practice work is run only when you ask: by `miyagi
test`, `advance` and `done`, which run the prompt's tests in your workspace.

#### Providers

Each job (`complete`, and `hint` later) has a provider in
`.miyagi/settings.toml`, checked in with the instance. `miyagi init` writes
one with every line commented out:

```toml
[complete]
kind = "anthropic"
model = "claude-opus-5-5"
# key_env = "ANTHROPIC_API_KEY"  # the default; the key itself never goes here
# timeout = 120                  # seconds without an answer, default 120 (hint: 20)

[hint]
kind = "openai-compatible"
model = "mlx-community/Qwen3-8B-4bit"
base_url = "http://127.0.0.1:8080/v1"
# key_env = "MY_SERVER_KEY"      # only if the server wants a key
```

`anthropic` reads its key from `ANTHROPIC_API_KEY` (or the variable named by
`key_env`). `openai-compatible` is any server speaking OpenAI's chat
completions API: `mlx_lm.server` for local models on Apple silicon
(`uv tool install mlx-lm`, then `mlx_lm.server --model <model> --port 8080`),
Ollama (`http://127.0.0.1:11434/v1`), LM Studio or llama.cpp's server.
`miyagi llm check` sends each job's provider a minimal request and reports
what works. A failing provider is one line and a non-zero exit, and changes
nothing. With a cloud provider, the kata's files listed above are sent to it.

### Practising

```bash
miyagi start python/fizzbuzz [--timebox 25m]  # continue, next step, or a new run
miyagi test                                   # run the prompt's tests in the workspace
miyagi advance [--force]                      # next prompt once the tests pass; the clock runs on
miyagi pause / miyagi resume
miyagi park                                   # stop for today, keep the step and prompt
miyagi status                                 # time so far, timebox left or overrun
miyagi reveal                                 # show the prompt's reference (recorded)
miyagi done easy|normal|hard|wrong [--note "..."] [--force]  # tests must pass, except for wrong
miyagi abandon [kata] [--run] [--restart]     # drop the attempt or run; --restart starts again
miyagi pane [kata]                            # in cmux: a pane in the workspace (start opens one)
```

`start` empties the workspace for a new run, then copies in each step's
starter files, tests and `PROMPT.md` on top of your work; `advance` does the
same for the next prompt. A timebox is a target: the clock keeps running
until you park or finish. You can finish a step before its last prompt; the
log then shows how far you got (`2/3 prompts`). A run's outcome is its worst
step.

### Log and schedule

```bash
miyagi log [skillset | skillset/kata] [--limit N | --all]
miyagi log add python/fizzbuzz easy --duration 25m [--at 2026-12-01T18:00] [--note "..."]
miyagi log edit 42.2 --outcome easy [--duration 20m] [--note "..."]   # 42 if one result
miyagi log rm 42 [--yes]
miyagi stats [skillset]
miyagi next [skillset] [-n 5]
```

Each completed run moves the kata between five boxes reviewed after 1, 3, 7,
14 and 30 days: `wrong` back to box 1, `hard` stays, `normal` up one, `easy`
up two. The box and due date are worked out from the log, so correcting the
log corrects them. `next` lists runs in progress first (parked ones first),
then what is due, then katas never practised.

### Web UI

```bash
miyagi serve [--port 7531]
```

The same katas, practice controls, log and schedule at
`http://127.0.0.1:7531/`, with prompts rendered. It listens on this machine
only and has no login. The active attempt is shown on every page, and a
notice appears when its timebox is spent.

## Development

Needs [uv](https://docs.astral.sh/uv/) (Python 3.14 comes through it) and
[OpenSpec](https://github.com/Fission-AI/OpenSpec) (`npm install -g @fission-ai/openspec`),
which `make scenarios` uses to read the specs.

```bash
make setup     # dependencies from uv.lock, and the pre-commit hooks
make help      # every target
make qa        # lint, type check, scenario check, tests with coverage: what CI runs
make scenarios # every openspec/specs scenario has a test with an @openspec reference
```

Releases: `make release` starts a release branch with the next version and its
`CHANGELOG.md` section; CI tags `v<version>` when its PR merges.

The targets every Python repository shares are in `mk/common.mk` and
`mk/python.mk`, kept in step by [frip](https://github.com/gotofritz/fripouille);
`Makefile` holds this repository's settings and own targets.

## Repository settings

The GitHub settings are Terraform in `infra/`: squash merges only, branches
deleted once merged, secret scanning and push protection, a `main` that changes
only through a pull request whose `make qa` and `Conventional Commit title`
checks pass, and no `claude/…` branches. Change a setting there, not on GitHub.

The state lives in [HCP Terraform](https://app.terraform.io), in a workspace
whose execution mode is **Local**: HCP only stores the state, and the GitHub
runner (or your machine) does the work. The `Terraform` workflow
(`.github/workflows/terraform.yml`) plans every pull request that touches
`infra/`, with the plan in the run summary, and applies on the merge to `main`.
Nothing else applies it.

The workflow needs these, under the repository's Settings, Secrets and
variables, Actions:

| Name | Kind | What |
| --- | --- | --- |
| `TF_CLOUD_ORGANIZATION` | variable | your HCP Terraform organization |
| `TF_WORKSPACE` | variable | this repository's workspace in it |
| `TF_API_TOKEN` | secret | an HCP Terraform user or team token |
| `TF_GITHUB_TOKEN` | secret | a fine-grained GitHub token for this repository only, with *Administration: read and write*; the built-in `GITHUB_TOKEN` cannot change settings or rulesets |

The GitHub token expires: put its date in a reminder.

To plan from your machine against the same state, copy `.env_template` to
`.env` (gitignored), fill it in, then:

```bash
source .env
terraform login   # once, for HCP Terraform
make infra        # shows the plan, applies only on yes
```

## Using this repository as a template

miyagi is the starting point for new projects. GitHub's *Use this template*
copies the files only: settings, secrets and variables are set up again for
each new repository.

1. **Create the repository** from this one with *Use this template* (it is
   marked a template by `is_template` in `infra/repository.tf`).
2. **Rename** everything called miyagi, on a branch (`chore-setup`, say). `git
   grep -n miyagi` lists them:
   - `pyproject.toml`: `name`, `description`; keep `version = "0.1.0"`, and
     delete `CHANGELOG.md` if the template had one
   - `src/miyagi/` to `src/<package>/`, and the import in
     `tests/test_package.py`
   - `README.md`: title, badges, the blurb; `SECURITY.md`: the link
   - `infra/repository.tf`: the `locals` at the top, with `is_template = false`
   - then `uv lock`
3. **HCP Terraform**: in your organization, create a workspace for the
   repository (*CLI-driven workflow*), and under its Settings, General, set
   *Execution mode* to **Local**. The `TF_API_TOKEN` of another repository can
   be reused.
4. **Repository variables and secrets**: the four in the table above, from
   the GitHub web page or with `gh`:

   ```bash
   gh variable set TF_CLOUD_ORGANIZATION --body <organization>
   gh variable set TF_WORKSPACE --body <workspace>
   gh secret set TF_API_TOKEN
   gh secret set TF_GITHUB_TOKEN
   ```

5. **Open the pull request** for the branch of step 2. It touches `infra/`, so
   the `Terraform` workflow plans it: the plan should import the repository
   (`infra/imports.tf`), create the `protect-main` and `blocked branches`
   rulesets, and move the merge settings to squash only. Anything else is a
   setting that differs from the Terraform.
6. **Merge it.** The merge applies the plan. From then on nothing, the owner
   included, pushes to `main` directly: every change goes through a pull
   request whose checks pass.
7. **Locally**: `make setup`, then `make qa`.
8. **By hand on GitHub**, which the Terraform does not cover: turn on
   *Private vulnerability reporting* (`SECURITY.md` points to it) and
   Dependabot alerts, under Settings, Advanced Security.

The coverage badge needs nothing: the first CI run on `main` creates the
`badges` branch it reads.

---

## License

[0BSD](LICENSE.md) — do whatever you like with it.
