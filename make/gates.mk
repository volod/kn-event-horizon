# The gates of a task, a milestone and a release, and the full quality suite.
##@ Gates

.PHONY: ci-checks ci ci-github ci-task ci-dev full-suite-start test-history test-group ci-local \
	ci-release group-gate release-heavy quality code-quality

CI_CHECKS := catalog-check contract-check format-check lint typecheck complexity-gate shell-lint-gate \
	fixture-check lint-md lint-spec-plan
# The checks run at the same time. Markdown is formatted first, so that no check reads a file while it
# changes. The output of each check stays together where make supports it.
ci-checks: env-check format-md ## Run every static check at the same time
	@$(MAKE) --no-print-directory --jobs --keep-going \
		$(if $(filter output-sync,$(.FEATURES)),--output-sync=target) $(CI_CHECKS)

ci: ci-checks test ## Run the required gate: checks and lightweight unit tests

ci-github: ci ## GitHub Actions entrypoint, the same gate as make ci

ci-task: ## Finish a task: make ci and the few database cases of the changed paths (BASE=<revision>)
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --checks --data-dir "$(DATA_ROOT)" --base "$(BASE)"

ci-dev: ci ## Development gate: make ci and the integration tests that are not heavy (make db-up first)
	@$(LOCAL_PYTEST) -m "$(DEV_TESTS)"

# The content that the full suite starts on; its pass holds only for that content.
full-suite-start:
	@"$(PY)" -m kn.quality.full_suite start --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)"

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
ci-release: group-gate ## Group gate or its recorded pass, scale and the pinned disposable adapter, for milestone audits and releases
	@$(WITH_ENV) kn_with_test_database \
		"$(PY)" -m tests.shared_runs --data-dir "$(DATA_ROOT)" release-heavy=75 test-inventree=25

group-gate:
	@env -u KN_TEST_DATABASE_URL "$(PY)" -m tests.task_gate --group --data-dir "$(DATA_ROOT)"

release-heavy:
	@$(LOCAL_PYTEST) --require-runs=release -m "heavy and not inventree" --ignore=tests/integration/test_integrity_history.py

quality: ci-checks coverage build ## Run the full local quality suite

code-quality: quality ## Alias for the full local quality suite
