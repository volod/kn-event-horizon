# shellcheck shell=bash
# InvenTree instance access for KN, the same for a local development instance and a separate node:
# the endpoint, its CA, the token file, and an access check. Source scripts/shared/common.sh and
# run kn_load_env first. Guide: docs/guide/inventree-instance.md.

KN_INVENTREE_CURL_TIMEOUT_SECONDS=20

# The default is the owner's vl-itree instance on this host
# (interchange/inventree/instances/vl-itree.yaml). The owner runs it. A name under
# localhost always means this host (RFC 6761), and an instance profile needs a dot.
KN_INVENTREE_URL_DEFAULT="https://inventree.localhost:18443"

# The Python of the project, for the manifest readers and the report.
kn_inventree_python() {
  local python="$PROJECT_ROOT/.venv/bin/python"
  [ -x "$python" ] || python="python3"
  printf '%s\n' "$python"
}

# kn_inventree_release_field tag|commit|repository|version|api: the pinned counterpart release from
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
  printf '%s\n' "${KN_INVENTREE_URL:-$KN_INVENTREE_URL_DEFAULT}"
}

# kn_inventree_notice: KN_VL_ITREE_DIR named the owner's vl-itree checkout, which KN once
# configured, moved and started. Nothing reads it now; say so, so that the line is removed.
kn_inventree_notice() {
  [ -n "${KN_VL_ITREE_DIR:-}" ] || return 0
  echo "NOTICE: KN_VL_ITREE_DIR is set (.env) but no longer used. KN never acts on a vl-itree" \
    "checkout: its stacks run from \$DATA_DIR/inventree-release/. Remove the line" \
    "(docs/guide/inventree-instance.md)." >&2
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

# kn_inventree_check [INSTANCE]: check a local or separate node over verified TLS with the token:
# versions and the roles the matching profile allows. With INSTANCE, its profile in
# interchange/inventree/instances/ must name this URL and CA before the token is sent, and its
# resources decide the allowed roles.
kn_inventree_check() {
  local url ca_file token_file header expected actual info roles profile=()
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
  if [ -n "${1:-}" ]; then
    actual="$(kn_inventree_fingerprint "$ca_file")" || return 1
    profile=(--instance "$1" --ca-sha256 "$actual")
    kn_inventree_access --url "$url" "${profile[@]}" profile || return 1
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
  kn_inventree_access --url "$url" "${profile[@]}" report --info "$info" --roles "$roles"
}

# kn_inventree_access ACTION...: the access rules (kn.interchange.inventree.access).
kn_inventree_access() {
  PYTHONPATH="$PROJECT_ROOT/src" "$(kn_inventree_python)" -m kn.interchange.inventree.access \
    --root "$PROJECT_ROOT" "$@"
}
