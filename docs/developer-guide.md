# Developer guide

[CONTRIBUTING.md](../CONTRIBUTING.md) says how to report a problem, and what a pull request needs.
[AGENTS.md](../AGENTS.md) has the architecture, the working rules, and what is easy to break.

## Set up

You need [uv](https://docs.astral.sh/uv/), which brings Python 3.14, and
[OpenSpec](https://github.com/Fission-AI/OpenSpec), which `make scenarios` uses to read the specs:

```bash
pnpm install -g @fission-ai/openspec

git clone https://github.com/gotofritz/miyagi.git
cd miyagi
make setup                # the dependencies from uv.lock, and the pre-commit hooks
uv run miyagi --help      # the command, from this clone
make install              # or install it, so that it runs from anywhere
```

Your katas are not in this repository. Make an instance somewhere else to try the app on, as in the
[user guide](user-guide.md#make-an-instance).

## Layout

```
src/miyagi/
  cli.py, web/       thin: parse input, call a service, render
  services/          the rules: catalogue, sessions, log, schedule, scaffold, verify
  instance.py        finding an instance, reading and writing kata files
  store.py           SQLite: connection, migrations, queries
  llm/               the providers
tests/
openspec/specs/      what miyagi does, one folder for each area
openspec/changes/    what is planned
infra/               the repository's settings on GitHub
```

Dependencies point down. [AGENTS.md](../AGENTS.md#architecture) has the rest, with the rules that no
single file shows.

## Checks

```bash
make qa          # all that must pass: lint, types, scenarios, tests with 95% coverage
make test        # the tests; narrow with ARGS="tests/test_cli.py -k name"
make scenarios   # every scenario in openspec/specs has a test that names it
```

`make help` lists every target. The ones every Python repository shares are in `mk/`, kept in step
by [frip](https://github.com/gotofritz/fripouille); `Makefile` holds this repository's own.

## Release

There is no release yet. `make release` starts a branch with the next version, worked out from the
titles of the merged pull requests, and its section in `CHANGELOG.md`. When its pull request merges,
CI tags the version and publishes it on GitHub.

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

Both tokens expire: put the date in a reminder. `frip setup github --renew`, from
[frip](https://github.com/gotofritz/fripouille), replaces them. The files in `infra/`
but `main.tf` and `imports.tf` are shared with other repositories, and frip manages
them too.

To plan from your machine against the same state, copy `.env_template` to
`.env` (gitignored), fill it in, then:

```bash
source .env
terraform login   # once, for HCP Terraform
make infra        # shows the plan, applies only on yes
```
