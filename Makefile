SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c

COVERAGE_MIN := 95
TERRAFORM ?= terraform

include mk/common.mk
include mk/python.mk

.PHONY: infra infra-env install release scenarios

qa: scenarios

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

install: ## Install the miyagi command from this clone
	uv tool install --reinstall .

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
