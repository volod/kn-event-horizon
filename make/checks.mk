# Formatting, lint, typing, code size and the content of fixtures and catalogs.
##@ Code Checks

.PHONY: format format-check lint typecheck complexity-gate shell-lint-gate fixture-check \
	catalog-check quality-report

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

fixture-check: ## Check test fixture files for credentials and personal data
	@"$(PY)" -m kn.quality.fixture_sanitization --root "$(PROJECT_ROOT)"

catalog-check: ## Check interface catalog parity, placeholders, key usage, and CLI literals
	@"$(PY)" -m kn.quality.catalogs --root "$(PROJECT_ROOT)"

quality-report: ## Report Python/shell files over the 250-line soft limit
	@find src tests scripts -type f \( -name '*.py' -o -name '*.sh' \) -print0 | \
		xargs -0 -r wc -l | awk '$$2 != "total" && $$1 > 250 {print}' | sort -nr
