# shellcheck shell=bash
# The vl-itree stacks KN runs on one host. Source common.sh, inventree.sh and inventree-local.sh,
# and run kn_load_env first. Guide: docs/guide/inventree-instance.md.
#
# DEV: the owner's vl-itree checkout as the default instance (Compose project "docker").
# TEST: the pinned release (deploy/versions.yaml) extracted under $DATA_DIR/inventree-test/ as
# instance "kn-inventree-test". CANDIDATE: any release ref under $DATA_DIR/inventree-candidate/ as
# "kn-inventree-candidate", for the upgrade check. Each named stack has its own containers,
# network, data, ports, CA and token, so all three can run at once.

# Port defaults, read by kn_inventree_ports through KN_INVENTREE_<PROFILE>_<NAME>_PORT_DEFAULT.
# Development HTTPS (18443) is in inventree.sh. KN's own PostgreSQL uses 15432.
# shellcheck disable=SC2034
{
  KN_INVENTREE_DEV_HTTP_PORT_DEFAULT=18080
  KN_INVENTREE_DEV_DB_PORT_DEFAULT=15433
  KN_INVENTREE_TEST_HTTPS_PORT_DEFAULT=28443
  KN_INVENTREE_TEST_HTTP_PORT_DEFAULT=28080
  KN_INVENTREE_TEST_DB_PORT_DEFAULT=25433
  KN_INVENTREE_CANDIDATE_HTTPS_PORT_DEFAULT=38443
  KN_INVENTREE_CANDIDATE_HTTP_PORT_DEFAULT=38080
  KN_INVENTREE_CANDIDATE_DB_PORT_DEFAULT=35433
}
KN_INVENTREE_TEST_INSTANCE="kn-inventree-test"
KN_INVENTREE_CANDIDATE_INSTANCE="kn-inventree-candidate"
# The deployable files of a vl-itree 2.x release that a named stack extracts.
KN_INVENTREE_DEPLOY_FILES="Makefile make scripts docker .env.example"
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

kn_inventree_dev_prepare() {
  local dir https http db url
  dir="$(kn_inventree_checkout "${1:-}")" || return 1
  read -r https http db < <(kn_inventree_ports DEV) && [ -n "$db" ] || return 1
  url="$(kn_inventree_url)"
  if [ "$url" != "https://$KN_INVENTREE_DEV_HOST:$https" ]; then
    echo "ERROR: KN_INVENTREE_URL names another node; the development setup serves" \
      "https://$KN_INVENTREE_DEV_HOST:$https. See docs/guide/inventree-instance.md." >&2
    return 1
  fi
  kn_inventree_local_prepare "$dir" "$https" "$http" "$db" "" || return 1
  echo "Ready. Start or update it with: make -C $dir up"
  echo "Then grant KN access: make inventree-dev-access VL_ITREE_DIR=$dir"
}

kn_inventree_dev_access() {
  local dir
  dir="$(kn_inventree_checkout "${1:-}")" || return 1
  kn_inventree_local_access "$dir"
}

# kn_inventree_named PROFILE: the instance name of TEST or CANDIDATE; nothing else is named here.
kn_inventree_named() {
  case "$1" in
    TEST) printf '%s\n' "$KN_INVENTREE_TEST_INSTANCE" ;;
    CANDIDATE) printf '%s\n' "$KN_INVENTREE_CANDIDATE_INSTANCE" ;;
    *) echo "ERROR: $1 is not a named InvenTree stack (TEST or CANDIDATE)" >&2; return 1 ;;
  esac
}

# kn_inventree_stack_root PROFILE: $DATA_DIR/inventree-test or $DATA_DIR/inventree-candidate.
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
  local root https
  root="$(kn_inventree_stack_root "$1")" || return 1
  read -r https _ _ < <(kn_inventree_ports "$1") && [ -n "$https" ] || return 1
  export KN_INVENTREE_URL="https://$KN_INVENTREE_DEV_HOST:$https"
  export KN_INVENTREE_CA_FILE="$root/secrets/root-ca.crt"
  export KN_INVENTREE_TOKEN_FILE="$root/secrets/token"
  unset KN_INVENTREE_CA_SHA256
}

# kn_inventree_stack_isolated SRC DIR: refuse when the stack directory DIR and the checkout SRC are
# the same directory or one holds the other. Preparing replaces files in DIR, and a real stack's
# settings and data live in its checkout.
kn_inventree_stack_isolated() {
  local src dir
  src="$(cd "$1" && pwd -P)" || return 1
  dir="$(mkdir -p "$2" && cd "$2" && pwd -P)" || return 1
  case "$dir/" in
    "$src/"*)
      echo "ERROR: the stack $dir is inside the checkout $src; set DATA_DIR elsewhere" >&2
      return 1 ;;
  esac
  case "$src/" in
    "$dir/"*)
      echo "ERROR: the checkout $src is inside the stack $dir; set DATA_DIR elsewhere" >&2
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

# kn_inventree_release_commit SRC REF: the commit of REF in the git checkout SRC.
kn_inventree_release_commit() {
  git -C "$1" rev-parse --verify --quiet "$2^{commit}" || {
    echo "ERROR: $1 has no release $2; fetch it there: git -C $1 fetch --tags" >&2
    return 1
  }
}

# kn_inventree_release_extract SRC COMMIT DIR PINNED: the deployable files of COMMIT into the new
# directory DIR. With PINNED 1 the release's image pins must equal deploy/versions.yaml.
kn_inventree_release_extract() {
  # shellcheck disable=SC2086  # the file list splits on purpose
  git -C "$1" archive --format=tar "$2" -- $KN_INVENTREE_DEPLOY_FILES | tar -x -C "$3" &&
    kn_inventree_checkout "$3" >/dev/null &&
    kn_inventree_supports "$3" ITREE_INSTANCE &&
    { [ "$4" != 1 ] || kn_inventree_release_pins "$3/docker/versions.env"; }
}

# kn_inventree_stack_prepare PROFILE SRC [REF]: extract release REF of the vl-itree git checkout
# SRC into the named stack and write its .env. TEST takes the pinned release and refuses other
# pins; CANDIDATE needs REF. A rerun replaces the release files and keeps .env and the data.
kn_inventree_stack_prepare() {
  local profile="$1" src ref="${3:-}" dir commit pinned="" work https http db item
  src="$(kn_inventree_checkout "${2:-}")" || return 1
  dir="$(kn_inventree_stack_dir "$profile")" || return 1
  kn_inventree_stack_isolated "$src" "$dir" || return 1
  if [ "$profile" = TEST ]; then
    ref="$(kn_inventree_release_field tag)" && pinned="$(kn_inventree_release_field commit)" ||
      return 1
  elif [ -z "$ref" ]; then
    echo "ERROR: name the candidate release: RELEASE=<tag, branch or commit of $src>" >&2
    return 1
  fi
  commit="$(kn_inventree_release_commit "$src" "$ref")" || return 1
  if [ -n "$pinned" ] && [ "$commit" != "$pinned" ]; then
    echo "ERROR: $ref is $commit in $src, but deploy/versions.yaml pins $pinned" >&2
    return 1
  fi
  read -r https http db < <(kn_inventree_ports "$profile") && [ -n "$db" ] || return 1
  work="$(mktemp -d "$dir/../release.XXXXXX")" || return 1
  if ! kn_inventree_release_extract "$src" "$commit" "$work" "$([ -n "$pinned" ] && echo 1)"; then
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
  )
}

kn_inventree_stack_check() {
  (
    kn_inventree_stack_env "$1" || exit 1
    kn_inventree_check
  )
}
