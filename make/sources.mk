# Loads of single source packages.
##@ Source Data

.PHONY: satcom-fetch satcom-validate satcom-import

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
		"$(VENV)/bin/kn" space satcom import --data-dir "$(DATA_ROOT)" $(SATCOM_STAGE_OPTION)
