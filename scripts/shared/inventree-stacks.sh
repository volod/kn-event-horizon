# shellcheck shell=bash
# The vl-itree stacks KN runs on one host. Source common.sh, inventree.sh, inventree-local.sh and
# inventree-release.sh, and run kn_load_env first. Guide: docs/guide/inventree-instance.md.
#
# DEV and TEST: the pinned release (deploy/versions.yaml) under $DATA_DIR/inventree-dev/ and
# $DATA_DIR/inventree-test/ as instances "kn-inventree-dev" and "kn-inventree-test". CANDIDATE: any
# release ref under $DATA_DIR/inventree-candidate/ as "kn-inventree-candidate", for the upgrade
# check. Each has its own containers, network, data, ports, CA and token, so all three run beside
# the owner's instance (vl-itree's default instance, Compose project "docker"), which KN never
# starts, stops or configures.

# Port defaults, read by kn_inventree_ports through KN_INVENTREE_<PROFILE>_<NAME>_PORT_DEFAULT.
# The owner's instance keeps 18443, 18080 and 15433, and KN's own PostgreSQL uses 15432.
# shellcheck disable=SC2034
{
  KN_INVENTREE_DEV_HTTPS_PORT_DEFAULT=48443
  KN_INVENTREE_DEV_HTTP_PORT_DEFAULT=48080
  KN_INVENTREE_DEV_DB_PORT_DEFAULT=45433
  KN_INVENTREE_TEST_HTTPS_PORT_DEFAULT=28443
  KN_INVENTREE_TEST_HTTP_PORT_DEFAULT=28080
  KN_INVENTREE_TEST_DB_PORT_DEFAULT=25433
  KN_INVENTREE_CANDIDATE_HTTPS_PORT_DEFAULT=38443
  KN_INVENTREE_CANDIDATE_HTTP_PORT_DEFAULT=38080
  KN_INVENTREE_CANDIDATE_DB_PORT_DEFAULT=35433
}
KN_INVENTREE_DEV_INSTANCE="kn-inventree-dev"
KN_INVENTREE_TEST_INSTANCE="kn-inventree-test"
KN_INVENTREE_CANDIDATE_INSTANCE="kn-inventree-candidate"
# Tracked instance profiles; a KN stack with one is checked against it.
KN_INVENTREE_INSTANCES="interchange/inventree/instances"
# The image that deletes files of another owner on a reset: the release's PostgreSQL pin.
KN_INVENTREE_CLEANUP_IMAGE="postgres"
# The release ref and commit a named stack was extracted from.
KN_INVENTREE_RELEASE_FILE=".kn-release"

# kn_inventree_ports PROFILE: print "HTTPS HTTP DB" for DEV, TEST or CANDIDATE after validating.
kn_inventree_ports() {
  local profile="$1" name default value ports=""
  for name in HTTPS HTTP DB; do
    default="KN_INVENTREE_${profile}_${name}_PORT_DEFAULT"
    value="KN_INVENTREE_${profile}_${name}_PORT"
    value="$(kn_inventree_port "$value" "${!value:-${!default}}")" || return 1
    ports="$ports $value"
  done
  printf '%s\n' "${ports# }"
}

# kn_inventree_named PROFILE: the instance name of DEV, TEST or CANDIDATE; nothing else is KN's.
kn_inventree_named() {
  case "$1" in
    DEV) printf '%s\n' "$KN_INVENTREE_DEV_INSTANCE" ;;
    TEST) printf '%s\n' "$KN_INVENTREE_TEST_INSTANCE" ;;
    CANDIDATE) printf '%s\n' "$KN_INVENTREE_CANDIDATE_INSTANCE" ;;
    *) echo "ERROR: $1 is not a named InvenTree stack (DEV, TEST or CANDIDATE)" >&2; return 1 ;;
  esac
}

# kn_inventree_stack_root PROFILE: $DATA_DIR/inventree-dev, -test or -candidate.
kn_inventree_stack_root() {
  local instance
  instance="$(kn_inventree_named "$1")" || return 1
  printf '%s/%s\n' "$DATA_DIR" "${instance#kn-}"
}

kn_inventree_stack_dir() {
  local root
  root="$(kn_inventree_stack_root "$1")" || return 1
  printf '%s/vl-itree\n' "$root"
}

# Point the KN_INVENTREE_* variables at a named stack. Call it in a subshell.
kn_inventree_stack_env() {
  local root https host
  root="$(kn_inventree_stack_root "$1")" || return 1
  host="$(kn_inventree_stack_host "$(kn_inventree_named "$1")")" || return 1
  read -r https _ _ < <(kn_inventree_ports "$1") && [ -n "$https" ] || return 1
  if [ "$(kn_inventree_setting "$root/vl-itree" INVENTREE_SITE_URL)" = \
    "https://$KN_INVENTREE_OLD_STACK_HOST:$https" ]; then
    echo "ERROR: $root/vl-itree/.env still has the site host $KN_INVENTREE_OLD_STACK_HOST; run make" \
      "inventree-${root##*-}-prepare and start the stack again" >&2
    return 1
  fi
  export KN_INVENTREE_URL="https://$host:$https"
  export KN_INVENTREE_CA_FILE="$root/secrets/root-ca.crt"
  export KN_INVENTREE_TOKEN_FILE="$root/secrets/token"
  unset KN_INVENTREE_CA_SHA256
}

# kn_inventree_stack_isolated SRC DIR: refuse when the stack directory DIR and the release source
# SRC are the same directory or one holds the other. Preparing replaces files in DIR, and a
# checkout named by VL_ITREE_SOURCE is only read.
kn_inventree_stack_isolated() {
  local src dir
  src="$(cd "$1" && pwd -P)" || return 1
  dir="$(mkdir -p "$2" && cd "$2" && pwd -P)" || return 1
  case "$dir/" in
    "$src/"*)
      echo "ERROR: the stack $dir is inside the release source $src; set DATA_DIR elsewhere" >&2
      return 1 ;;
  esac
  case "$src/" in
    "$dir/"*)
      echo "ERROR: the release source $src is inside the stack $dir; set DATA_DIR elsewhere" >&2
      return 1 ;;
  esac
}

# kn_inventree_stack_named PROFILE DIR: refuse unless DIR/.env names the profile's instance and
# keeps the data in DIR. Without the name, vl-itree acts on the default instance, the owner's.
kn_inventree_stack_named() {
  local instance
  instance="$(kn_inventree_named "$1")" || return 1
  if [ "$(kn_inventree_setting "$2" ITREE_INSTANCE)" != "$instance" ] ||
    [ -n "$(kn_inventree_setting "$2" ITREE_DATA_DIR)" ]; then
    echo "ERROR: $2/.env must set ITREE_INSTANCE=$instance and no ITREE_DATA_DIR;" \
      "refusing to act on another InvenTree stack" >&2
    return 1
  fi
}

# kn_inventree_stack_prepare PROFILE [REF [SOURCE]]: extract a vl-itree release into the named
# stack and write its .env. DEV and TEST take the pinned release from KN's clone and refuse other
# pins. CANDIDATE needs REF, a tag, branch or commit of the manifest repository, or of the local
# checkout SOURCE, which is only read. A rerun replaces the release files and keeps .env and data.
kn_inventree_stack_prepare() {
  local profile="$1" ref="${2:-}" dir src commit pinned="" work https http db item
  dir="$(kn_inventree_stack_dir "$profile")" || return 1
  if [ "$profile" = CANDIDATE ]; then
    src="$(kn_inventree_release_source "${3:-}")" &&
      commit="$(kn_inventree_release_candidate "$src" "$ref")" || return 1
  else
    src="$(kn_inventree_release_clone)" && ref="$(kn_inventree_release_field tag)" &&
      commit="$(kn_inventree_release_pinned)" || return 1
    pinned=1
  fi
  kn_inventree_stack_isolated "$src" "$dir" || return 1
  read -r https http db < <(kn_inventree_ports "$profile") && [ -n "$db" ] || return 1
  work="$(mktemp -d "$dir/../release.XXXXXX")" || return 1
  if ! kn_inventree_release_extract "$src" "$commit" "$work" "$pinned"; then
    rm -rf "$work"
    echo "ERROR: release $ref of $src cannot run as a named KN stack" >&2
    return 1
  fi
  for item in $KN_INVENTREE_DEPLOY_FILES; do
    rm -rf "${dir:?}/$item"
    mv "$work/$item" "$dir/$item" || { rm -rf "$work"; return 1; }
  done
  rm -rf "$work"
  printf 'release=%s\ncommit=%s\n' "$ref" "$commit" >"$dir/$KN_INVENTREE_RELEASE_FILE"
  kn_inventree_local_prepare "$dir" "$https" "$http" "$db" "$(kn_inventree_named "$profile")" ||
    return 1
  echo "Ready: release $ref ($commit) as $(kn_inventree_named "$profile") in $dir"
}

# kn_inventree_stack_prepared PROFILE: print the stack directory when it is prepared and named.
kn_inventree_stack_prepared() {
  local dir
  dir="$(kn_inventree_stack_dir "$1")" || return 1
  if [ ! -f "$dir/.env" ] || [ ! -f "$dir/scripts/itree.sh" ]; then
    echo "ERROR: no prepared stack in $dir; run make inventree-$(printf '%s' "$1" |
      tr '[:upper:]' '[:lower:]')-prepare first (docs/guide/inventree-instance.md)" >&2
    return 1
  fi
  kn_inventree_stack_named "$1" "$dir" || return 1
  printf '%s\n' "$dir"
}

# kn_inventree_stack_run PROFILE COMMAND...: vl-itree's launcher in a named stack (up, down, ...).
kn_inventree_stack_run() {
  local profile="$1" dir
  shift
  dir="$(kn_inventree_stack_prepared "$profile")" || return 1
  (cd "$dir" && bash scripts/itree.sh "$@")
}

kn_inventree_stack_access() {
  (
    kn_inventree_stack_env "$1" || exit 1
    dir="$(kn_inventree_stack_prepared "$1")" || exit 1
    kn_inventree_local_access "$dir"
  ) && kn_inventree_stack_check "$1"
}

# kn_inventree_stack_check PROFILE: check a named stack with its own URL, CA and token, and against
# its tracked instance profile when it has one.
kn_inventree_stack_check() {
  (
    kn_inventree_stack_env "$1" || exit 1
    instance="$(kn_inventree_named "$1")" || exit 1
    [ -f "$PROJECT_ROOT/$KN_INVENTREE_INSTANCES/$instance.yaml" ] || instance=""
    kn_inventree_check "$instance"
  )
}

# kn_inventree_instance_check [INSTANCE]: a KN stack with its own URL, CA and token; any other
# instance, such as the owner's vl-itree, with the KN_INVENTREE_* variables.
kn_inventree_instance_check() {
  local profile
  case "${1:-}" in
    kn-*)
      profile="$(printf '%s' "${1#kn-inventree-}" | tr '[:lower:]' '[:upper:]')"
      if [ "$(kn_inventree_named "$profile" 2>/dev/null)" != "$1" ]; then
        echo "ERROR: $1 is not a KN stack (kn-inventree-dev, -test or -candidate)" >&2
        return 1
      fi
      kn_inventree_stack_check "$profile" ;;
    *) kn_inventree_check "${1:-}" ;;
  esac
}

# kn_inventree_stack_data_remove DIR: delete DIR/.data. Files of another owner, which vl-itree
# 2.0.0 left, are deleted in a container of the release's pinned PostgreSQL image, as root with no
# network, that sees only DIR. KN runs no sudo.
kn_inventree_stack_data_remove() {
  local image
  rm -rf "${1:?}/.data" 2>/dev/null && return 0
  image="$KN_INVENTREE_CLEANUP_IMAGE:$(kn_inventree_pin "$1" POSTGRES_TAG)@$(kn_inventree_pin "$1" POSTGRES_DIGEST)"
  echo "Deleting files of another owner in $1/.data with $image"
  docker run --rm --network none --entrypoint rm -v "$1:/stack" "$image" -rf /stack/.data &&
    [ ! -e "$1/.data" ]
}

# kn_inventree_stack_reset PROFILE: stop a named stack and delete its data, CA and tokens. The
# release files and .env stay, so the next up starts an empty instance with a new CA.
kn_inventree_stack_reset() {
  local dir root
  dir="$(kn_inventree_stack_prepared "$1")" && root="$(kn_inventree_stack_root "$1")" || return 1
  kn_inventree_stack_run "$1" down || return 1
  if ! kn_inventree_stack_data_remove "$dir" || ! rm -rf "${root:?}/secrets"; then
    echo "ERROR: could not delete the data of $dir; see docs/guide/inventree-instance.md" >&2
    return 1
  fi
  echo "Reset $(kn_inventree_named "$1"): its data, CA and tokens are deleted. Start it again with" \
    "make inventree-$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')-up, then -access"
}
