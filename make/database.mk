# The local PostGIS database and its schemas.
##@ Database

.PHONY: db-up db-down db-reset db-verify db-upgrade db-rebuild

db-up: ## Start the local PostGIS database, wait for healthy, and apply the role bootstrap
	@$(WITH_ENV) kn_db_up

db-down: ## Stop the local database service and keep its data volume
	@$(WITH_ENV) kn_db_down

db-reset: ## Delete the local database volume and start the database from empty
	@$(WITH_ENV) kn_db_reset

db-verify: ## Probe schemas, roles, and privileges in the running database (rolled back)
	@$(WITH_ENV) kn_db_verify

db-upgrade: ## Apply Python platform policy and versioned Alembic migrations
	@$(WITH_ENV) kn_db_govern upgrade

db-rebuild: ## Rebuild all disposable KN schemas (requires KN_ENVIRONMENT=development)
	@$(WITH_ENV) kn_db_govern rebuild
