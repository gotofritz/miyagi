SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c

COVERAGE_MIN := 95
TERRAFORM ?= terraform

include mk/common.mk
include mk/python.mk

.PHONY: infra infra-env install scenarios

qa: scenarios

# CI applies infra/ on merge to main (.github/workflows/terraform.yml); this is
# for a plan, or an apply in a pinch, from this machine, against the same state
# in HCP Terraform (`terraform login` once first).
infra: infra-env ## Terraform: show GitHub repo setting changes, apply on yes (needs the variables in .env_template)
	$(TERRAFORM) -chdir=infra init -input=false
	$(TERRAFORM) -chdir=infra apply

infra-env: ## Check the variables make infra needs are set
	@for v in GITHUB_TOKEN TF_CLOUD_ORGANIZATION TF_WORKSPACE; do \
		if [ -z "$${!v:-}" ]; then echo "$$v not set: see .env_template and docs/developer-guide.md" >&2; exit 1; fi; \
	done

install: ## Install the miyagi command from this clone
	uv tool install --reinstall .

scenarios: ## Check every scenario in openspec/specs has an @openspec test reference, and every reference resolves
	uv run pytest --tb=short --no-header -q tests/test_scenarios.py
