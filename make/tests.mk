# Test tiers and single suites. make/config.mk defines the tiers and how they start the database.
##@ Tests

.PHONY: test test-integration test-heavy test-task task-local coverage model-baseline \
	test-bilingual bilingual-acceptance

test: ## Run the lightweight unit tests in parallel, the set that GitHub Actions runs
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m pytest $(PYTEST_CACHE) $(PARALLEL) -m "$(UNIT_TESTS)"

test-integration: ## Run the database integration tests that are not heavy, in parallel (starts the database if needed; TESTS=<path>)
	@$(LOCAL_PYTEST) -m "$(DEV_TESTS)" $(TESTS)

test-heavy: ## Run the heavy tests: long runs, scale, and large memory (starts the database if needed; TESTS=<path>)
	@$(LOCAL_PYTEST) -m "$(HEAVY_TESTS)" $(TESTS)

test-task: ## Run the unit tests and the database cases of the changed paths (BASE=<revision>)
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --data-dir "$(DATA_ROOT)" --base "$(BASE)"

task-local:
	@$(LOCAL_PYTEST) --require-runs=task -m "not heavy" "@$$TASK_LIST"

coverage: ## Run the unit and integration tests that are not heavy and enforce the coverage floor (starts the database if needed)
	@$(LOCAL_PYTEST) -m "$(COVERAGE_TESTS)" --cov=kn --cov-report=term-missing

model-baseline: ## Check registered-model fixture rebuilds and retain evidence (make db-up first)
	@$(WITH_ENV) kn_db_test_env || exit 1; \
		mkdir -p "$$DATA_DIR/model-baseline"; \
		artifact_dir=$$(mktemp -d "$$DATA_DIR/model-baseline/check-XXXXXXXX") || exit 1; \
		"$(PY)" -m pytest $(PYTEST_CACHE) tests/integration/test_model_baseline.py \
		--basetemp "$$artifact_dir/fixtures" --junitxml "$$artifact_dir/results.xml"

BILINGUAL_PYTEST = mkdir -p "$(DATA_ROOT)/e2e"; \
	artifact_dir=$$(mktemp -d "$(DATA_ROOT)/e2e/bilingual-XXXXXXXX") || exit 1; \
	"$(PY)" -m pytest $(PYTEST_CACHE) tests/e2e tests/i18n --e2e-artifacts "$$artifact_dir"

test-bilingual: ## Check available bilingual paths and save evidence under DATA_DIR/e2e
	@$(BILINGUAL_PYTEST)

bilingual-acceptance: ## Require full bilingual release acceptance; fail on open paths
	@$(BILINGUAL_PYTEST) --require-bilingual-release
