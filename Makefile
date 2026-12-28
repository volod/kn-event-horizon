# KN Event Horizon developer entrypoints.
SHELL := /bin/bash
PROJECT_ROOT := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))

# Owner helpers come first: in their argument mode (HUMAN_MODE) no other target may exist.
include $(PROJECT_ROOT)/make/human.mk
ifeq ($(HUMAN_MODE),)
VENV := $(PROJECT_ROOT)/.venv
PY := $(VENV)/bin/python
PYTHON_VERSION ?= 3.12
# DATA_DIR resolves as in the shell helpers (kn_load_env): from .env when it sets it, else from the
# environment, else .data, with a relative path from the project root. Recipes quote it.
DATA_ROOT := $(shell source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && \
	printf '%s' "$$DATA_DIR")
$(if $(DATA_ROOT),,$(error cannot resolve DATA_DIR with scripts/shared/common.sh))
PYTEST_CACHE := -o "cache_dir=$(DATA_ROOT)/cache/pytest"
# Test tiers. GitHub Actions runs only the lightweight unit tests (make ci). A task runs the
# affected suites and required database checks (make ci-task, kn.quality.task_policy).
# The full suite adds every database test that is not heavy and the Jena check (make ci-local). The
# heavy tests, which need large memory or a long run time, run before a release or after a change of
# the storage design (make ci-release), one at a time on a computer with less than 24 GiB of memory.
# A test rebuild empties intact KN schemas (tests/integration/fast_rebuild.py).
# Coverage measures every test that is not heavy (make coverage, make quality).
# tests/conftest.py defines the same expressions, and tests/deploy/test_ci_workflow.py checks that
# they agree.
UNIT_TESTS := not integration and not heavy
DEV_TESTS := integration and not heavy
HEAVY_TESTS := heavy
COVERAGE_TESTS := not heavy
# Tests run in parallel processes (pytest-xdist). With auto, tests/worker_sizing.py sizes the count
# from the CPUs, the available memory and, for database runs, the server's free connections and
# lock table; a number overrides it, and PYTEST_WORKERS=0 runs one process.
PYTEST_WORKERS ?= auto
PARALLEL := -n $(PYTEST_WORKERS)
# pytest against the integration database, each worker on a clone of its own. A database that is
# not running is started for the run and stopped when it ends; one that is already running
# (make db-up) stays up. Each run records its workers, resources and duration under test-runs/.
# --run-evidence=DIR stays one argument: pytest reads the command line before it loads the plugin
# that defines the option, and would take a separate value for a test path.
LOCAL_PYTEST = test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }; \
	source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
	kn_with_test_database "$(PY)" -m pytest $(PYTEST_CACHE) $(PARALLEL) \
	--run-evidence="$(DATA_ROOT)/test-runs"
BILINGUAL_PYTEST = mkdir -p "$(DATA_ROOT)/e2e"; \
	artifact_dir=$$(mktemp -d "$(DATA_ROOT)/e2e/bilingual-XXXXXXXX") || exit 1; \
	"$(PY)" -m pytest $(PYTEST_CACHE) tests/e2e tests/i18n --e2e-artifacts "$$artifact_dir"

export RUFF_CACHE_DIR := $(DATA_ROOT)/cache/ruff
export MYPY_CACHE_DIR := $(DATA_ROOT)/cache/mypy

.DEFAULT_GOAL := help

.PHONY: help bootstrap venv lock run doctor format format-check lint typecheck test coverage \
	test-integration test-heavy test-task ci-task ci-dev full-suite-start ci-local ci-release skos-reference-tools skos-reference-check \
	complexity-gate shell-lint-gate fixture-check format-md lint-md lint-doc-links lint-spec-plan plan-status plan-task plan-prompt plan-diff \
	ci-checks ci ci-github build quality code-quality quality-report \
	db-up db-down db-reset db-verify

help: ## List available targets
	@awk 'BEGIN {FS = ":.*## "; print "Usage: make <target>\n"} /^[a-zA-Z0-9_.-]+:.*## / {printf "  %-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## Create/update .venv from uv.lock, check host prerequisites, install pinned tools
	@command -v uv >/dev/null 2>&1 || { echo "ERROR: uv is required"; exit 1; }
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
		uv sync --locked --extra dev --python "$(PYTHON_VERSION)"
	@"$(PY)" -m kn.quality.prerequisites --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)" --install

venv: bootstrap ## Alias for bootstrap

.PHONY: env-check
env-check: ## Check that .venv matches uv.lock
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
		uv sync --frozen --extra dev --python "$(PYTHON_VERSION)" --check >/dev/null 2>&1 || \
		{ echo "ERROR: $(VENV) does not match uv.lock; run make bootstrap"; exit 1; }

lock: ## Refresh uv.lock after dependency changes
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; uv lock

run: ## Run the kn project identity command
	@test -x "$(VENV)/bin/kn" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@"$(VENV)/bin/kn" info

doctor: ## Verify required tools, files, and the installed package
	@command -v git >/dev/null
	@command -v uv >/dev/null
	@command -v make >/dev/null
	@test -f pyproject.toml -a -f uv.lock -a -f AGENTS.md
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@"$(PY)" -c 'import kn; print(kn.project_info().distribution)'
	@"$(PY)" -m kn.quality.prerequisites --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)"

format: ## Format production code and tests with Ruff, and changed Markdown
	@"$(VENV)/bin/ruff" format src tests
	@"$(VENV)/bin/ruff" check --fix src tests
	@$(MAKE) --no-print-directory format-md

format-check: ## Check Python formatting without changing files
	@"$(VENV)/bin/ruff" format --check src tests

lint: ## Run Ruff lint checks
	@"$(VENV)/bin/ruff" check src tests

typecheck: ## Run mypy over production code
	@"$(VENV)/bin/mypy" --python-version "$(PYTHON_VERSION)"

test: ## Run the lightweight unit tests in parallel, the set that GitHub Actions runs
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m pytest $(PYTEST_CACHE) $(PARALLEL) -m "$(UNIT_TESTS)"

coverage: ## Run the unit and integration tests that are not heavy and enforce the coverage floor (starts the database if needed)
	@$(LOCAL_PYTEST) -m "$(COVERAGE_TESTS)" --cov=kn --cov-report=term-missing

test-integration: ## Run the database integration tests that are not heavy, in parallel (starts the database if needed; TESTS=<path>)
	@$(LOCAL_PYTEST) -m "$(DEV_TESTS)" $(TESTS)

test-heavy: ## Run the heavy tests: long runs, scale, and large memory (starts the database if needed; TESTS=<path>)
	@$(LOCAL_PYTEST) -m "$(HEAVY_TESTS)" $(TESTS)

.PHONY: task-unit task-local task-heavy
test-task: ## Run affected tests for the working tree (BASE=<revision>)
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --data-dir "$(DATA_ROOT)" --base "$(BASE)"

task-unit:
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m pytest $(PYTEST_CACHE) $(PARALLEL) --require-runs=task -m "$(UNIT_TESTS)" "@$$TASK_LIST"

task-heavy:
	@$(LOCAL_PYTEST) --require-runs=task -m "heavy" "@$$TASK_LIST"

task-local:
	@$(LOCAL_PYTEST) --require-runs=task -m "not heavy" "@$$TASK_LIST"

.PHONY: model-baseline
model-baseline: ## Check registered-model fixture rebuilds and retain evidence (make db-up first)
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_test_env || exit 1; \
		mkdir -p "$$DATA_DIR/model-baseline"; \
		artifact_dir=$$(mktemp -d "$$DATA_DIR/model-baseline/check-XXXXXXXX") || exit 1; \
		"$(PY)" -m pytest $(PYTEST_CACHE) tests/integration/test_model_baseline.py \
		--basetemp "$$artifact_dir/fixtures" --junitxml "$$artifact_dir/results.xml"

complexity-gate: ## Fail on Radon D-or-worse or cognitive complexity above 15
	@output="$$($(VENV)/bin/radon cc src tests -s -n D)"; \
		if [ -n "$$output" ]; then printf '%s\n' "$$output"; exit 1; fi
	@mkdir -p "$(DATA_ROOT)/cache/complexipy"
	@cd "$(DATA_ROOT)/cache/complexipy"; \
		output="$$($(VENV)/bin/complexipy "$(PROJECT_ROOT)/src" "$(PROJECT_ROOT)/tests" \
		--max-complexity-allowed 15 --failed --ignore-complexity --color no --plain --sort desc)"; \
		if [ -n "$$output" ]; then printf '%s\n' "$$output"; exit 1; fi

shell-lint-gate: ## Check every tracked shell script with bash and ShellCheck
	@find scripts -type f -name '*.sh' -print0 | xargs -0 -r -n1 bash -n
	@find scripts -type f -name '*.sh' -print0 | \
		xargs -0 -r "$(VENV)/bin/shellcheck" -x -P SCRIPTDIR -S warning

format-md: ## Format the Markdown files that differ from the last commit
	@"$(PY)" -m kn.quality.markdown_format --root "$(PROJECT_ROOT)"

lint-md: format-md ## Format changed Markdown, lint all of it, and then validate relative links
	@find README.md AGENTS.md CLAUDE.md GEMINI.md docs -name '*.md' -print0 | \
		xargs -0 -n 8 -P 4 "$(PY)" -m pymarkdown scan
	@$(MAKE) --no-print-directory lint-doc-links

lint-doc-links: ## Check that relative Markdown links and anchors resolve and code fences close
	@"$(PY)" -m kn.quality.doc_links --root "$(PROJECT_ROOT)"

lint-spec-plan: ## Check capability registry, plan tasks, closed-research register and records index
	@"$(PY)" -m kn.quality.plan_integrity --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn.quality.research_register --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn.quality.record_index --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn.quality.record_outcomes --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn.quality.known_limits --root "$(PROJECT_ROOT)"

plan-status: ## Count tasks by lane/status and show priority and next-task prompts
	@"$(PY)" -m kn.quality.plan_summary --root "$(PROJECT_ROOT)" \
		--data-dir "$(DATA_ROOT)"

plan-task: ## Print one open task with its rules, dependencies and specification section (TASK=<id>)
	@test -n "$(TASK)" || { echo "ERROR: set TASK=<task id>"; exit 1; }
	@"$(PY)" -m kn.quality.plan_summary --root "$(PROJECT_ROOT)" \
		--data-dir "$(DATA_ROOT)" task "$(TASK)"

plan-prompt: ## Print only the next task prompt for an agent CLI (LANE=agent|human)
	@"$(PY)" -m kn.quality.plan_summary --root "$(PROJECT_ROOT)" prompt "$(or $(LANE),agent)"

plan-diff: ## List plan tasks removed, added and changed since BASE (default: where the branch left main)
	@"$(PY)" -m kn.quality.plan_summary --root "$(PROJECT_ROOT)" diff $(if $(BASE),"$(BASE)")

fixture-check: ## Check test fixture files for credentials and personal data
	@"$(PY)" -m kn.quality.fixture_sanitization --root "$(PROJECT_ROOT)"

CI_CHECKS := catalog-check contract-check format-check lint typecheck complexity-gate shell-lint-gate \
	fixture-check lint-md lint-spec-plan
# The checks run at the same time. Markdown is formatted first, so that no check reads a file while it
# changes. The output of each check stays together where make supports it.
ci-checks: env-check format-md ## Run every static check at the same time
	@$(MAKE) --no-print-directory --jobs --keep-going \
		$(if $(filter output-sync,$(.FEATURES)),--output-sync=target) $(CI_CHECKS)

ci: ci-checks test ## Run the required gate: checks and lightweight unit tests

ci-github: ci ## GitHub Actions entrypoint, the same gate as make ci

ci-task: ## Check affected behavior and static rules, with every unit test for shared inputs
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --checks --data-dir "$(DATA_ROOT)" --base "$(BASE)"

ci-dev: ci ## Development gate: make ci and the integration tests that are not heavy (make db-up first)
	@$(LOCAL_PYTEST) -m "$(DEV_TESTS)"

# The content that the full suite starts on; its pass holds only for that content.
full-suite-start:
	@"$(PY)" -m kn.quality.full_suite start --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)"

.PHONY: test-group test-history
test-history: ## Recover the synthetic group history from durable inputs
	@$(LOCAL_PYTEST) --require-runs=group -m "heavy" tests/integration/test_integrity_history.py

test-group: ## Run transaction checks and the isolated group history in sequence
	@$(LOCAL_PYTEST) --require-runs=boundary -m "$(DEV_TESTS)"
	@$(MAKE) --no-print-directory test-history

ci-local: full-suite-start ci test-group ## Record the group gate including durable recovery and SKOS
	@$(MAKE) --no-print-directory skos-reference-check
	@"$(PY)" -m kn.quality.full_suite record --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)"

.NOTPARALLEL: ci-release ci-local
# The group gate reuses a pass that tested the same content, as ci-task does. The heavy tests and the
# adapter run together when memory allows it, on one server that outlives both. The adapter is one
# process, so it gets the smaller share.
ci-release: group-gate ## Group gate or its recorded pass, scale and the pinned disposable adapter, for group audits and releases
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_with_test_database \
		"$(PY)" -m tests.shared_runs --data-dir "$(DATA_ROOT)" release-heavy=75 test-inventree=25
.PHONY: release-heavy group-gate
group-gate:
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --group --data-dir "$(DATA_ROOT)"

release-heavy:
	@$(LOCAL_PYTEST) --require-runs=release -m "heavy and not inventree" --ignore=tests/integration/test_integrity_history.py

skos-reference-tools: ## Install the pinned Java 21 runtime and Apache Jena for skos-reference-check
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@"$(PY)" -m kn.quality.prerequisites --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)" \
		--install --tool temurin_jre --tool apache_jena

skos-reference-check: ## Validate every SKOS export with the pinned Apache Jena RIOT (local only)
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && \
		"$(PY)" -m kn.quality.skos_reference --root "$(PROJECT_ROOT)" --data-dir "$$DATA_DIR"

build: ## Build source and wheel distributions
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; uv build

quality: ci-checks coverage build ## Run the full local quality suite

code-quality: quality ## Alias for the full local quality suite

db-up: ## Start the local PostGIS database, wait for healthy, and apply the role bootstrap
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_up

db-down: ## Stop the local database service and keep its data volume
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_down

db-reset: ## Delete the local database volume and start the database from empty
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_reset

db-verify: ## Probe schemas, roles, and privileges in the running database (rolled back)
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_verify

# InvenTree stacks (docs/guide/inventree-instance.md). KN's own stacks run vl-itree releases from
# KN's clone under $(DATA_ROOT)/inventree-release/; KN never acts on a vl-itree checkout or on the
# owner's checkout. RELEASE is the candidate's tag, branch or commit; VL_ITREE_SOURCE=/abs/path
# takes it from a local checkout, read-only. INSTANCE names an instance profile in
# interchange/inventree/instances/.
INVENTREE_SHELL = source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree.sh"; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree-local.sh"; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree-release.sh"; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree-stacks.sh"; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree-testing.sh"; \
	source "$(PROJECT_ROOT)/scripts/shared/inventree-grant.sh"; kn_inventree_notice
RELEASE ?=
VL_ITREE_SOURCE ?=
INSTANCE ?=

.PHONY: inventree-check inventree-write-access test-inventree \
	inventree-dev-prepare inventree-dev-up inventree-dev-access inventree-dev-check \
	inventree-dev-seed inventree-dev-down inventree-dev-reset \
	inventree-test-prepare inventree-test-up inventree-test-access inventree-test-check \
	inventree-test-seed inventree-test-down inventree-test-reset \
	inventree-candidate-prepare inventree-candidate-up inventree-candidate-access \
	inventree-candidate-check inventree-candidate-seed inventree-candidate-down \
	inventree-candidate-reset
inventree-check: ## Check an InvenTree instance: versions and the roles its profile allows (INSTANCE=<id>)
	@$(INVENTREE_SHELL); kn_inventree_instance_check "$(INSTANCE)"

inventree-write-access: ## Grant the approved write roles on a local write-approved instance (INSTANCE=<id>)
	@$(INVENTREE_SHELL); kn_inventree_write_access "$(INSTANCE)"

inventree-dev-prepare: ## Extract the pinned vl-itree release into the development stack
	@$(INVENTREE_SHELL); kn_inventree_stack_prepare DEV

inventree-dev-up: ## Start or update the development stack (instance kn-inventree-dev)
	@$(INVENTREE_SHELL); kn_inventree_stack_run DEV up

inventree-dev-access: ## Give KN view-only access to the development stack and check it
	@$(INVENTREE_SHELL); kn_inventree_stack_access DEV

inventree-dev-check: ## Check the development stack over verified TLS with its token
	@$(INVENTREE_SHELL); kn_inventree_stack_check DEV

inventree-dev-seed: ## Load the synthetic catalogue into the running development stack and check it
	@$(INVENTREE_SHELL); kn_inventree_seed DEV

inventree-dev-down: ## Stop and remove the development stack containers; its data is kept
	@$(INVENTREE_SHELL); kn_inventree_stack_run DEV down

inventree-dev-reset: ## Stop the development stack and delete its data, CA and tokens
	@$(INVENTREE_SHELL); kn_inventree_stack_reset DEV

inventree-test-prepare: ## Extract the pinned vl-itree release into the test stack
	@$(INVENTREE_SHELL); kn_inventree_stack_prepare TEST

inventree-test-up: ## Start or update the test stack (instance kn-inventree-test)
	@$(INVENTREE_SHELL); kn_inventree_stack_run TEST up

inventree-test-access: ## Give KN view-only access to the test stack and check it
	@$(INVENTREE_SHELL); kn_inventree_stack_access TEST

inventree-test-check: ## Check the test stack over verified TLS with its token
	@$(INVENTREE_SHELL); kn_inventree_stack_check TEST

inventree-test-seed: ## Load the synthetic catalogue into the running test stack and check it
	@$(INVENTREE_SHELL); kn_inventree_seed TEST

inventree-test-down: ## Stop and remove the test stack containers; its data is kept
	@$(INVENTREE_SHELL); kn_inventree_stack_run TEST down

inventree-test-reset: ## Stop the test stack and delete its data, CA and tokens
	@$(INVENTREE_SHELL); kn_inventree_stack_reset TEST

inventree-candidate-prepare: ## Extract RELEASE (VL_ITREE_SOURCE: from a local checkout) as the candidate stack
	@$(INVENTREE_SHELL); kn_inventree_stack_prepare CANDIDATE "$(RELEASE)" "$(VL_ITREE_SOURCE)"

inventree-candidate-up: ## Start or update the candidate stack (instance kn-inventree-candidate)
	@$(INVENTREE_SHELL); kn_inventree_stack_run CANDIDATE up

inventree-candidate-access: ## Give KN view-only access to the candidate stack and check it
	@$(INVENTREE_SHELL); kn_inventree_stack_access CANDIDATE

inventree-candidate-check: ## Check the candidate stack over verified TLS with its token
	@$(INVENTREE_SHELL); kn_inventree_stack_check CANDIDATE

inventree-candidate-seed: ## Load the synthetic catalogue into the running candidate stack and check it
	@$(INVENTREE_SHELL); kn_inventree_seed CANDIDATE

inventree-candidate-down: ## Stop and remove the candidate stack containers; its data is kept
	@$(INVENTREE_SHELL); kn_inventree_stack_run CANDIDATE down

inventree-candidate-reset: ## Stop the candidate stack and delete its data, CA and tokens
	@$(INVENTREE_SHELL); kn_inventree_stack_reset CANDIDATE

test-inventree: ## Run the inventree tests on the seeded test stack; starts and stops it and the database when needed
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }; \
		$(INVENTREE_SHELL); kn_with_test_database kn_with_inventree_test_stack "$(PY)" -m pytest $(PYTEST_CACHE) --require-runs=live -m "inventree"

quality-report: ## Report Python/shell files over the 250-line soft limit
	@find src tests scripts -type f \( -name '*.py' -o -name '*.sh' \) -print0 | \
		xargs -0 -r wc -l | awk '$$2 != "total" && $$1 > 250 {print}' | sort -nr

.PHONY: contract-check contract-compile satcom-fetch satcom-validate satcom-import db-upgrade
contract-check: ## Validate open contracts and check committed generated/ output byte for byte
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract lint
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract compile --check
	@"$(PY)" -m kn.quality.key_derivations --root "$(PROJECT_ROOT)"

contract-compile: ## Refresh the committed generated/contracts/ output for review
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract compile

.PHONY: contract-toolchain-check
contract-toolchain-check: ## Run the locked external linter/exporter in an isolated tool environment
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
		mkdir -p "$$DATA_DIR/contract-toolchain"; \
		artifact_dir=$$(mktemp -d "$$DATA_DIR/contract-toolchain/check-XXXXXXXX") || exit 1; \
		tool=(uv run --locked --isolated --only-group contract-tools \
		--python "$(PYTHON_VERSION)" datacontract); \
		"$${tool[@]}" --version >"$$artifact_dir/version.txt" && \
		"$${tool[@]}" lint tests/contracts/fixtures/valid.yaml \
		--json-schema src/kn/contracts/resources/odcs-3.1.0.json --no-inline-references \
		--output-format json --output "$$artifact_dir/lint.json" && \
		"$${tool[@]}" export jsonschema tests/contracts/fixtures/valid.yaml \
		--output "$$artifact_dir/export.json"

satcom-fetch: ## Stage the configured SATCOM package without writing to the database
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && cd "$(PROJECT_ROOT)" && \
		"$(VENV)/bin/kn" space satcom fetch --data-dir "$(DATA_ROOT)"

satcom-validate: ## Validate the supplied SATCOM package without writing
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && cd "$(PROJECT_ROOT)" && \
		"$(VENV)/bin/kn" space satcom validate --data-dir "$(DATA_ROOT)"

ifneq ($(filter satcom-fetch,$(MAKECMDGOALS)),)
satcom-import: satcom-fetch
satcom-import: SATCOM_STAGE_OPTION := --staged
endif

satcom-import: ## Archive and import SATCOM into the governed database
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && cd "$(PROJECT_ROOT)" && \
		KN_DATABASE_URL="postgresql://postgres@127.0.0.1:$$(kn_db_host_port)/kn" \
		KN_DATABASE_PASSWORD_FILE="$$(kn_db_password_file)" \
		"$(VENV)/bin/kn" space satcom import --data-dir "$(DATA_ROOT)" $(SATCOM_STAGE_OPTION)

db-upgrade: ## Apply Python platform policy and versioned Alembic migrations
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_govern upgrade

.PHONY: db-rebuild
db-rebuild: ## Rebuild all disposable KN schemas (requires KN_ENVIRONMENT=development)
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; kn_db_govern rebuild

.PHONY: catalog-check test-bilingual bilingual-acceptance
catalog-check: ## Check interface catalog parity, placeholders, key usage, and CLI literals
	@"$(PY)" -m kn.quality.catalogs --root "$(PROJECT_ROOT)"

test-bilingual: ## Check available bilingual paths and save evidence under DATA_DIR/e2e
	@$(BILINGUAL_PYTEST)

bilingual-acceptance: ## Require full bilingual release acceptance; fail on open paths
	@$(BILINGUAL_PYTEST) --require-bilingual-release

.PHONY: seed-import seed-check
seed-import: ## Stage deterministic vocabulary seeds, fixtures, and row reconciliation for review
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
		"$(VENV)/bin/kn" vocabulary import-proposals --data-dir "$(DATA_ROOT)"

seed-check: ## Reconcile proposals and compare staged outputs with checked-in reviewed content
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env; \
		"$(VENV)/bin/kn" vocabulary import-proposals --check --data-dir "$(DATA_ROOT)"

endif
