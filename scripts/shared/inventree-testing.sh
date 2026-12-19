# shellcheck shell=bash
# Test runs against a named InvenTree stack: the seed account and catalogue, and the lifecycle of
# a run. Source common.sh, inventree.sh, inventree-local.sh, inventree-release.sh and
# inventree-stacks.sh, and run kn_load_env first. Guide: docs/guide/inventree-instance.md, "Test runs".

# The test-only writer. It exists only in named stacks; kn_inventree_seed refuses any other. It is
# staff because InvenTree 1.7.6 lets only staff create parameter templates; never superuser.
KN_INVENTREE_SEED_STAFF=1
KN_INVENTREE_SEED_USER="kn-seed"
KN_INVENTREE_SEED_GROUP="kn-seed-write"
KN_INVENTREE_SEED_RIGHTS="view add change"
KN_INVENTREE_SEED_CATALOGUE="tests/fixtures/inventree/seed/catalogue.json"
KN_INVENTREE_COMPOSE_PROJECT_LABEL="com.docker.compose.project"

# kn_inventree_stack_running PROFILE: whether a container of the named stack is running.
kn_inventree_stack_running() {
  local instance
  instance="$(kn_inventree_named "$1")" || return 1
  [ -n "$(docker ps --quiet --filter "label=$KN_INVENTREE_COMPOSE_PROJECT_LABEL=$instance" \
    --filter status=running 2>/dev/null)" ]
}

# kn_inventree_stack_server PROFILE: the server container, after checking that it belongs to the
# named stack's Compose project, so that nothing runs in another stack, such as the owner's.
kn_inventree_stack_server() {
  local instance dir server project
  instance="$(kn_inventree_named "$1")" || return 1
  dir="$(kn_inventree_stack_prepared "$1")" || return 1
  server="$(kn_inventree_server "$dir")"
  project="$(docker inspect --format "{{index .Config.Labels \"$KN_INVENTREE_COMPOSE_PROJECT_LABEL\"}}" \
    "$server" 2>/dev/null)"
  if [ "$project" != "$instance" ]; then
    echo "ERROR: $server is not a container of $instance; is the stack up?" >&2
    return 1
  fi
  printf '%s\n' "$server"
}

kn_inventree_seed_token_file() {
  printf '%s/secrets/seed-token\n' "$(kn_inventree_stack_root "$1")"
}

# kn_inventree_seed PROFILE [--verify-only]: create the test-only writer in the named stack, then
# load the synthetic catalogue through the API and check its counts.
kn_inventree_seed() {
  (
    profile="$1"
    shift
    server="$(kn_inventree_stack_server "$profile")" || exit 1
    dir="$(kn_inventree_stack_prepared "$profile")" || exit 1
    kn_inventree_stack_env "$profile" || exit 1
    token_file="$(kn_inventree_seed_token_file "$profile")" || exit 1
    (umask 077 && mkdir -p "$(dirname "$KN_INVENTREE_CA_FILE")") || exit 1
    kn_inventree_stack_run "$profile" export-ca "$KN_INVENTREE_CA_FILE" >/dev/null || exit 1
    kn_inventree_account "$dir" "$server" "$KN_INVENTREE_SEED_USER" "$KN_INVENTREE_SEED_GROUP" \
      "$KN_INVENTREE_SEED_RIGHTS" "$token_file" "$KN_INVENTREE_SEED_STAFF" || exit 1
    PYTHONPATH="$PROJECT_ROOT/src" "$(kn_inventree_python)" \
      -m kn.interchange.inventree.seed_command --url "$KN_INVENTREE_URL" \
      --ca-file "$KN_INVENTREE_CA_FILE" --token-file "$token_file" \
      --catalogue "$PROJECT_ROOT/$KN_INVENTREE_SEED_CATALOGUE" "$@"
  )
}

# kn_inventree_test_ready: give KN its view-only access, seed, and export the KN_TEST_INVENTREE_*
# variables that the inventree tests read.
kn_inventree_test_ready() {
  kn_inventree_stack_access TEST && kn_inventree_seed TEST || return 1
  kn_inventree_stack_env TEST || return 1
  KN_TEST_INVENTREE_URL="$KN_INVENTREE_URL"
  KN_TEST_INVENTREE_CA_FILE="$KN_INVENTREE_CA_FILE"
  KN_TEST_INVENTREE_TOKEN_FILE="$KN_INVENTREE_TOKEN_FILE"
  KN_TEST_INVENTREE_SEED_TOKEN_FILE="$(kn_inventree_seed_token_file TEST)"
  KN_TEST_INVENTREE_CATALOGUE="$PROJECT_ROOT/$KN_INVENTREE_SEED_CATALOGUE"
  export KN_TEST_INVENTREE_URL KN_TEST_INVENTREE_CA_FILE KN_TEST_INVENTREE_TOKEN_FILE \
    KN_TEST_INVENTREE_SEED_TOKEN_FILE KN_TEST_INVENTREE_CATALOGUE
}

# kn_inventree_test_stop: remove the test stack's containers; its data directory is kept.
kn_inventree_test_stop() {
  kn_inventree_stack_run TEST down >/dev/null 2>&1 ||
    echo "WARNING: could not stop the test stack; run make inventree-test-down" >&2
}

# kn_with_inventree_test_stack COMMAND...: run COMMAND against the seeded test stack. A stack that
# is not running is started for the run and stopped when it ends, also after a failure or an
# interrupt. A stack that was already running is left running.
kn_with_inventree_test_stack() {
  local status=0
  kn_inventree_stack_prepared TEST >/dev/null || return 1
  if kn_inventree_stack_running TEST; then
    kn_inventree_test_ready || return 1
    "$@" || status=$?
    return "$status"
  fi
  echo "Starting the InvenTree test stack for this run; it stops again when the run ends."
  trap 'kn_inventree_test_stop; exit 130' INT
  trap 'kn_inventree_test_stop; exit 143' TERM
  if kn_inventree_stack_run TEST up && kn_inventree_test_ready; then
    "$@" || status=$?
  else
    status=1
  fi
  trap - INT TERM
  kn_inventree_test_stop
  echo "Stopped the InvenTree test stack that this run started; its data is kept."
  return "$status"
}
