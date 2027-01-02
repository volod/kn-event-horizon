# Data contracts, vocabulary seeds and the SKOS exports.
##@ Contracts and Vocabularies

.PHONY: contract-check contract-compile contract-toolchain-check seed-import seed-check \
	skos-reference-tools skos-reference-check

contract-check: ## Validate open contracts and check committed generated/ output byte for byte
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract lint
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract compile --check
	@"$(PY)" -m kn.quality.key_derivations --root "$(PROJECT_ROOT)"

contract-compile: ## Refresh the committed generated/contracts/ output for review
	@cd "$(PROJECT_ROOT)" && "$(VENV)/bin/kn" contract compile

contract-toolchain-check: ## Run the locked external linter/exporter in an isolated tool environment
	@$(WITH_ENV) \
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

seed-import: ## Stage deterministic vocabulary seeds, fixtures, and row reconciliation for review
	@$(WITH_ENV) \
		"$(VENV)/bin/kn" vocabulary import-proposals --data-dir "$(DATA_ROOT)"

seed-check: ## Reconcile proposals and compare staged outputs with checked-in reviewed content
	@$(WITH_ENV) \
		"$(VENV)/bin/kn" vocabulary import-proposals --check --data-dir "$(DATA_ROOT)"

skos-reference-tools: ## Install the pinned Java 21 runtime and Apache Jena for skos-reference-check
	@$(REQUIRE_VENV)
	@"$(PY)" -m kn.quality.prerequisites --root "$(PROJECT_ROOT)" --data-dir "$(DATA_ROOT)" \
		--install --tool temurin_jre --tool apache_jena

skos-reference-check: ## Validate every SKOS export with the pinned Apache Jena RIOT (local only)
	@$(REQUIRE_VENV)
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && \
		"$(PY)" -m kn.quality.skos_reference --root "$(PROJECT_ROOT)" --data-dir "$$DATA_DIR"
