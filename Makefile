# Developer tasks. Run `make` or `make help` to list them.
#
# A target shows up in `make help` when its rule line ends in `## description`.
# Variables can be set on the command line, e.g. `make test ARGS="tests/test_package.py -k version"`.

.DEFAULT_GOAL := help
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c

ARGS ?=
TERRAFORM ?= terraform

.PHONY: help audit coverage coverage-badge infra infra-env install lint lint-fix qa release scenarios test \
	test-cov test-hooks typecheck

help: ## List the available targets
	@echo "Usage: make <target> [VAR=value]"
	@echo
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

audit: ## Check the locked Python dependencies for known vulnerabilities
	uv export --all-groups --no-emit-project --format requirements-txt --quiet \
		| uvx pip-audit --strict --disable-pip --requirement /dev/stdin

coverage: ## Open the latest coverage report (from make test-cov) in a web browser
	uv run python -m webbrowser "file://$(CURDIR)/htmlcov/index.html"

# CI publishes the JSON to the `badges` branch; the README badge renders it.
coverage-badge: ## Write the last test run's coverage total to badge-out/coverage.json (shields.io endpoint)
	mkdir -p badge-out; \
	pct=$$(uv run coverage report --format=total); \
	if [ "$$pct" -ge 90 ]; then color=brightgreen; \
	elif [ "$$pct" -ge 80 ]; then color=green; \
	elif [ "$$pct" -ge 70 ]; then color=yellowgreen; \
	elif [ "$$pct" -ge 60 ]; then color=yellow; \
	elif [ "$$pct" -ge 50 ]; then color=orange; \
	else color=red; fi; \
	printf '{"schemaVersion": 1, "label": "coverage", "message": "%s%%", "color": "%s"}\n' \
		"$$pct" "$$color" > badge-out/coverage.json

# CI applies infra/ on merge to main (.github/workflows/terraform.yml); this is
# for a plan, or an apply in a pinch, from this machine, against the same state
# in HCP Terraform (`terraform login` once first).
infra: infra-env ## Terraform: show GitHub repo setting changes, apply on yes (needs the variables in .env_template)
	$(TERRAFORM) -chdir=infra init -input=false
	$(TERRAFORM) -chdir=infra apply

infra-env: ## Check the variables make infra needs are set
	@for v in GITHUB_TOKEN TF_CLOUD_ORGANIZATION TF_WORKSPACE; do \
		if [ -z "$${!v:-}" ]; then echo "$$v not set: see .env_template and README.md" >&2; exit 1; fi; \
	done

install: ## Install the dependencies from uv.lock and the git hooks (pre-commit)
	uv sync --locked --all-groups
	uv run pre-commit install

lint: ## Run ruff (non-mutating)
	uv run ruff check src/ tests/
	uv run ruff format --check src/ tests/

lint-fix: ## Fix linting issues
	uv run ruff check --fix src/ tests/
	uv run ruff format src/ tests/

qa: lint typecheck scenarios test-cov ## Run linting, type checking, the scenario check and tests with coverage

# Run from a clean checkout. Leaves you on the new branch (or on a detached
# origin/main if nothing is releasable); push it and open a PR. When the PR
# merges, the CI release job tags v<version> and publishes the GitHub release.
release: ## Start a release branch: bump the version and CHANGELOG.md from the commits since the last tag
	git diff --quiet HEAD || { echo "Commit or stash your changes first" >&2; exit 1; }
	git fetch origin main --tags
	git switch --detach origin/main
	next=$$(uv run cz bump --get-next --yes); \
	git switch -c chore-release-v$$next; \
	uv run cz bump --version-files-only --yes; \
	git add pyproject.toml uv.lock CHANGELOG.md; \
	git commit -m "chore(release): v$$next"; \
	echo "Push chore-release-v$$next and open a PR; CI tags v$$next when it merges."

scenarios: ## Check every scenario in openspec/specs has an @openspec test reference, and every reference resolves
	uv run pytest --tb=short --no-header -q tests/test_scenarios.py

test: ## Run tests, without coverage (pass a path or other pytest args as ARGS="...")
	uv run pytest --tb=short $(ARGS)

test-cov: ## Run tests with coverage, failing under 95%, and write htmlcov/ (pass extra pytest args as ARGS="...")
	uv run pytest --tb=short --cov=src --cov-report=html:htmlcov --cov-fail-under=95 $(ARGS)

test-hooks: ## Run the regression tests for the Claude Code hooks in .claude/hooks (not part of qa)
	bash .claude/hooks/test-caveman-patterns.sh
	bash .claude/hooks/test-check-tdd.sh
	bash .claude/hooks/test-check-branch-name.sh

typecheck: ## Run ty for static type checking
	uv run ty check src tests
