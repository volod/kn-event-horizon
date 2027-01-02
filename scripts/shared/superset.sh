# shellcheck shell=bash
# The BI service of deploy/compose.yaml. Source scripts/shared/common.sh and run kn_load_env first.

KN_SUPERSET_SERVICE="superset"
KN_SUPERSET_WAIT_TIMEOUT_SECONDS=180

# Create the secrets of the service that are missing. They exist only under DATA_DIR/secrets/.
kn_superset_secrets() {
  KN_SUPERSET_PASSWORD_FILE="$DATA_DIR/secrets/superset-password"
  export KN_SUPERSET_PASSWORD_FILE
  kn_db_ensure_password superset "$KN_SUPERSET_PASSWORD_FILE" || return 1
  kn_db_ensure_password superset-admin "$DATA_DIR/secrets/superset-admin-password" || return 1
  kn_db_ensure_secret "$DATA_DIR/secrets/superset-secret-key"
}

kn_superset_up() {
  kn_db_up || return 1
  kn_superset_secrets || return 1
  "$PROJECT_ROOT/.venv/bin/kn" db superset >/dev/null || return 1
  kn_compose build --quiet "$KN_SUPERSET_SERVICE" || return 1
  kn_compose run --rm --no-deps -T "$KN_SUPERSET_SERVICE" python /app/kn/bootstrap.py || {
    echo "ERROR: the metadata database of Superset was not prepared; see the output above" >&2
    return 1
  }
  if ! kn_compose up --detach --no-deps --wait \
    --wait-timeout "$KN_SUPERSET_WAIT_TIMEOUT_SECONDS" "$KN_SUPERSET_SERVICE"; then
    kn_compose logs --tail "$KN_DB_LOG_TAIL_LINES" "$KN_SUPERSET_SERVICE" >&2
    echo "ERROR: Superset did not become healthy; see the output above." >&2
    return 1
  fi
  echo "Superset runs on the internal network of the stack" \
    "(user admin, password in $DATA_DIR/secrets/superset-admin-password)"
}

kn_superset_down() {
  kn_compose rm --stop --force "$KN_SUPERSET_SERVICE"
}

kn_superset_verify() {
  kn_compose exec -T "$KN_SUPERSET_SERVICE" python /app/kn/verify.py
}

kn_superset_running() {
  [ -n "$(kn_compose ps --status running --quiet "$KN_SUPERSET_SERVICE" 2>/dev/null)" ]
}

# Test the service at the current files. A service that was not running is stopped again, also after a
# failure or an interrupt. The subshell keeps its trap apart from the one of kn_with_test_database.
kn_superset_test() (
  kn_superset_running || trap 'kn_superset_down >/dev/null 2>&1' EXIT
  kn_superset_up && kn_superset_verify
)
