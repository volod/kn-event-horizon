# Shared variables and recipe helpers of the make targets.
VENV := $(PROJECT_ROOT)/.venv
PY := $(VENV)/bin/python
PYTHON_VERSION ?= 3.12
# DATA_DIR resolves as in the shell helpers (kn_load_env): from .env when it sets it, else from the
# environment, else .data, with a relative path from the project root. Recipes quote it.
DATA_ROOT := $(shell source "$(PROJECT_ROOT)/scripts/shared/common.sh" && kn_load_env && \
	printf '%s' "$$DATA_DIR")
$(if $(DATA_ROOT),,$(error cannot resolve DATA_DIR with scripts/shared/common.sh))
PYTEST_CACHE := -o "cache_dir=$(DATA_ROOT)/cache/pytest"

# Tool caches live under DATA_DIR so the project root stays clean.
export RUFF_CACHE_DIR := $(DATA_ROOT)/cache/ruff
export MYPY_CACHE_DIR := $(DATA_ROOT)/cache/mypy

# Prefix for a recipe line that needs .env, DATA_DIR and the uv link mode resolved. It goes on when
# a step fails; a recipe that must stop there joins the same commands with &&.
WITH_ENV = source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kn_load_env;

# Recipe guard. Usage: @$(REQUIRE_VENV).
REQUIRE_VENV = test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }

# Test tiers. GitHub Actions runs only the lightweight unit tests (make ci). A task adds the
# few database cases of its changed paths (make ci-task, kn.quality.task_policy).
# The full suite adds every database test that is not heavy and the Jena check (make ci-local). The
# heavy tests, which need large memory or a long run time, run before a release or after a change of
# the storage design (make ci-release), one at a time on a computer with less than 24 GiB of memory.
# A test rebuild empties intact KN schemas (tests/integration/fast_rebuild.py).
# Coverage measures every test that is not heavy (make coverage, make quality).
# tests/conftest.py defines the same expressions. Keep them equal.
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
LOCAL_PYTEST = $(REQUIRE_VENV); \
	$(WITH_ENV) \
	kn_with_test_database "$(PY)" -m pytest $(PYTEST_CACHE) $(PARALLEL) \
	--run-evidence="$(DATA_ROOT)/test-runs"
