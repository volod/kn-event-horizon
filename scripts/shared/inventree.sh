# shellcheck shell=bash
# InvenTree instance access for KN, the same for a local development instance and a separate node:
# the endpoint, its CA, the token file, and a view-only check. Source scripts/shared/common.sh and
# run kn_load_env first. Guide: docs/guide/inventree-instance.md.

# The InvenTree roles the KN account may view, from the exchange design.
KN_INVENTREE_VIEW_ROLES="part_category part purchase_order"
KN_INVENTREE_CURL_TIMEOUT_SECONDS=20

# The default is the local development instance (scripts/shared/inventree-stacks.sh).
KN_INVENTREE_DEV_HTTPS_PORT_DEFAULT=18443
KN_INVENTREE_DEV_HOST="localhost"

# The Python of the project, for the manifest readers and the report.
kn_inventree_python() {
  local python="$PROJECT_ROOT/.venv/bin/python"
  [ -x "$python" ] || python="python3"
  printf '%s\n' "$python"
}

# kn_inventree_release_field tag|commit|version|api: the pinned counterpart release from
# deploy/versions.yaml, the single source of the target (kn.interchange.inventree.release).
kn_inventree_release_field() {
  PYTHONPATH="$PROJECT_ROOT/src" "$(kn_inventree_python)" -m kn.interchange.inventree.release \
    --root "$PROJECT_ROOT" "$1"
}

# kn_inventree_release_pins FILE: true when a release's docker/versions.env has the manifest pins.
kn_inventree_release_pins() {
  PYTHONPATH="$PROJECT_ROOT/src" "$(kn_inventree_python)" -m kn.interchange.inventree.release \
    --root "$PROJECT_ROOT" check-pins "$1"
}

kn_inventree_url() {
  local port="${KN_INVENTREE_DEV_HTTPS_PORT:-$KN_INVENTREE_DEV_HTTPS_PORT_DEFAULT}"
  printf '%s\n' "${KN_INVENTREE_URL:-https://$KN_INVENTREE_DEV_HOST:$port}"
}

kn_inventree_ca_file() {
  kn_resolve_path "${KN_INVENTREE_CA_FILE:-$DATA_DIR/secrets/inventree/root-ca.crt}"
}

kn_inventree_token_file() {
  kn_resolve_path "${KN_INVENTREE_TOKEN_FILE:-$DATA_DIR/secrets/inventree/token}"
}

kn_inventree_port() {
  local name="$1" value="$2"
  if [[ "$value" =~ ^[1-9][0-9]{0,4}$ ]] && [ "$value" -le 65535 ]; then
    printf '%s\n' "$value"
    return 0
  fi
  echo "ERROR: $name must be a port from 1 to 65535, got '$value'" >&2
  return 1
}

kn_inventree_fingerprint() {
  openssl x509 -in "$1" -noout -fingerprint -sha256 | sed 's/^[^=]*=//' | tr -d ':' |
    tr '[:upper:]' '[:lower:]'
}

# Check a local or separate node over verified TLS with the token: versions and view-only roles.
kn_inventree_check() {
  local url ca_file token_file header expected actual info roles
  url="$(kn_inventree_url)"
  ca_file="$(kn_inventree_ca_file)"
  token_file="$(kn_inventree_token_file)"
  if [ "${url#https://}" = "$url" ]; then
    echo "ERROR: KN_INVENTREE_URL must be an https:// URL" >&2
    return 1
  fi
  command -v curl >/dev/null || { echo "ERROR: curl is required" >&2; return 1; }
  [ -s "$ca_file" ] || { echo "ERROR: CA file $ca_file is missing (KN_INVENTREE_CA_FILE)" >&2; return 1; }
  [ -s "$token_file" ] || {
    echo "ERROR: token file $token_file is missing (KN_INVENTREE_TOKEN_FILE)" >&2
    return 1
  }
  if [ -n "${KN_INVENTREE_CA_SHA256:-}" ]; then
    expected="$(printf '%s' "$KN_INVENTREE_CA_SHA256" | tr -d ':' | tr '[:upper:]' '[:lower:]')"
    actual="$(kn_inventree_fingerprint "$ca_file")" || return 1
    if [ "$actual" != "$expected" ]; then
      echo "ERROR: $ca_file does not have the fingerprint in KN_INVENTREE_CA_SHA256" >&2
      return 1
    fi
  fi
  header="$(umask 077 && mktemp)" || return 1
  # The token reaches curl through a private file, never on a command line.
  printf 'Authorization: Token %s\n' "$(head -n 1 "$token_file")" >"$header"
  info="$(curl -fsS --max-time "$KN_INVENTREE_CURL_TIMEOUT_SECONDS" --cacert "$ca_file" \
    -H @"$header" "${url%/}/api/")" &&
    roles="$(curl -fsS --max-time "$KN_INVENTREE_CURL_TIMEOUT_SECONDS" --cacert "$ca_file" \
      -H @"$header" "${url%/}/api/user/me/roles/")"
  local status=$?
  rm -f "$header"
  if [ "$status" -ne 0 ]; then
    echo "ERROR: $url did not answer with verified TLS and the token (curl exit $status)" >&2
    return 1
  fi
  kn_inventree_report "$url" "$info" "$roles"
}

kn_inventree_report() {
  local target api
  target="$(kn_inventree_release_field version)" && api="$(kn_inventree_release_field api)" ||
    return 1
  KN_INFO="$2" KN_ROLES_JSON="$3" KN_ROLES="$KN_INVENTREE_VIEW_ROLES" \
    KN_TARGET="$target" KN_TARGET_API="$api" \
    "$(kn_inventree_python)" -I - "$1" <<'PY'
import json, os, sys
info = json.loads(os.environ["KN_INFO"])
roles = json.loads(os.environ["KN_ROLES_JSON"])
version, api = str(info.get("version")), str(info.get("apiVersion"))
print(f"InvenTree {version} (API {api}) at {sys.argv[1]}, user {roles.get('username')}")
if (version, api) != (os.environ["KN_TARGET"], os.environ["KN_TARGET_API"]):
    print(f"WARNING: the target release is {os.environ['KN_TARGET']} (API {os.environ['KN_TARGET_API']})")
granted = roles.get("roles") or {}
problems = [name for name in os.environ["KN_ROLES"].split() if "view" not in (granted.get(name) or [])]
problems += [name for name, rights in granted.items() if set(rights or []) - {"view"}]
if roles.get("is_staff") or roles.get("is_superuser"):
    problems.append("staff or superuser")
if problems:
    sys.exit("ERROR: the token must be view-only with the KN roles: " + ", ".join(sorted(set(problems))))
print("Access is view-only: " + ", ".join(sorted(k for k, v in granted.items() if v)))
PY
}
