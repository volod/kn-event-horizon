# InvenTree instances and stacks (docs/guide/inventree-instance.md). KN's own stacks run vl-itree releases from
# KN's clone under $(DATA_ROOT)/inventree-release/; KN never acts on a vl-itree checkout or on the
# owner's checkout. RELEASE is the candidate's tag, branch or commit; VL_ITREE_SOURCE=/abs/path
# takes it from a local checkout, read-only. INSTANCE names an instance profile in
# interchange/inventree/instances/.
##@ InvenTree

INVENTREE_SHELL = $(WITH_ENV) \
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
	@$(REQUIRE_VENV); \
		$(INVENTREE_SHELL); kn_with_test_database kn_with_inventree_test_stack "$(PY)" -m pytest $(PYTEST_CACHE) --require-runs=live -m "inventree"
