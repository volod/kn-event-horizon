# The BI service over the analytics schema (docs/impl/current/dashboard-platform.md).
##@ Superset

SUPERSET_SHELL = $(WITH_ENV) source "$(PROJECT_ROOT)/scripts/shared/superset.sh";

.PHONY: superset-up superset-down test-superset

superset-up: ## Build and start Superset with its metadata database, roles and analytics connection
	@$(SUPERSET_SHELL) kn_superset_up

superset-down: ## Stop Superset and keep its dashboards and users
	@$(SUPERSET_SHELL) kn_superset_down

# No other gate runs it, because the service takes long to start. A milestone audit runs it when its group
# changed the service, and a person runs it on request.
test-superset: ## Test languages, roles and SQL Lab limits on the real Superset; starts and stops it when needed (over a minute)
	@$(SUPERSET_SHELL) kn_with_test_database kn_superset_test
