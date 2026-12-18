# shellcheck shell=bash
# The development instance: the vl-itree checkout of this host, at the pinned release, as vl-itree's
# default instance. Source common.sh, inventree.sh, inventree-local.sh and inventree-stacks.sh, and
# run kn_load_env first. Guide: docs/guide/inventree-instance.md.

KN_VL_ITREE_REMOTE="origin"
# Where Debian and Ubuntu read a locally trusted CA.
KN_INVENTREE_TRUSTED_CA="/usr/local/share/ca-certificates/vl-itree-root-ca.crt"

# kn_inventree_dev_release DIR: refuse a checkout that is not at the pinned vl-itree release, or
# whose release files are changed. KN is tested against that release only.
kn_inventree_dev_release() {
  local dir="$1" tag pinned commit
  tag="$(kn_inventree_release_field tag)" && pinned="$(kn_inventree_release_field commit)" ||
    return 1
  commit="$(git -C "$dir" rev-parse --verify --quiet "HEAD^{commit}")" || commit="no git commit"
  if [ "$commit" != "$pinned" ]; then
    echo "ERROR: $dir is at $commit, but deploy/versions.yaml pins the release $tag ($pinned)." \
      "Use it: make inventree-dev-link VL_ITREE_DIR=\"$dir\"" >&2
    return 1
  fi
  # shellcheck disable=SC2086  # the file list splits on purpose
  if ! git -C "$dir" diff --quiet HEAD -- $KN_INVENTREE_DEPLOY_FILES; then
    echo "ERROR: $dir has changed files of the release $tag; see: git -C \"$dir\" status" >&2
    return 1
  fi
}

# kn_inventree_dev_run DIR COMMAND: vl-itree's launcher in the prepared checkout.
kn_inventree_dev_run() {
  if [ ! -f "$1/.env" ]; then
    echo "ERROR: $1 is not prepared; run make inventree-dev-prepare first" >&2
    return 1
  fi
  (cd "$1" && bash scripts/itree.sh "$2")
}

kn_inventree_dev_up() {
  local dir
  dir="$(kn_inventree_checkout "${1:-}")" && kn_inventree_dev_release "$dir" &&
    kn_inventree_dev_run "$dir" up
}

kn_inventree_dev_down() {
  local dir
  dir="$(kn_inventree_checkout "${1:-}")" && kn_inventree_dev_run "$dir" down
}

kn_inventree_dev_prepare() {
  local dir https http db url
  dir="$(kn_inventree_checkout "${1:-}")" && kn_inventree_dev_release "$dir" || return 1
  read -r https http db < <(kn_inventree_ports DEV) && [ -n "$db" ] || return 1
  url="$(kn_inventree_url)"
  if [ "$url" != "https://$KN_INVENTREE_DEV_HOST:$https" ]; then
    echo "ERROR: KN_INVENTREE_URL names another node; the development setup serves" \
      "https://$KN_INVENTREE_DEV_HOST:$https. See docs/guide/inventree-instance.md." >&2
    return 1
  fi
  kn_inventree_local_prepare "$dir" "$https" "$http" "$db" "" || return 1
  echo "Ready: $dir. Start or update it with: make inventree-dev-up"
  echo "Then grant KN access: make inventree-dev-access"
}

kn_inventree_dev_access() {
  local dir
  dir="$(kn_inventree_checkout "${1:-}")" || return 1
  kn_inventree_local_access "$dir"
}

# kn_inventree_dev_fetch DIR: clone the pinned release into DIR when it is absent or empty, else
# fetch its tag there. The tag is forced, because git keeps an old one when a release is published
# again under the same tag.
kn_inventree_dev_fetch() {
  local dir="$1" tag repository ref
  tag="$(kn_inventree_release_field tag)" || return 1
  if [ ! -e "$dir" ] || [ -z "$(ls -A "$dir")" ]; then
    repository="$(kn_inventree_release_field repository)" || return 1
    echo "Cloning $repository at $tag into $dir"
    git -c advice.detachedHead=false clone --quiet --branch "$tag" "$repository" "$dir"
    return
  fi
  kn_inventree_checkout "$dir" >/dev/null || return 1
  ref="refs/tags/$tag"
  git -C "$dir" fetch --quiet --force "$KN_VL_ITREE_REMOTE" "$ref:$ref"
}

# kn_inventree_dev_checkout DIR: put DIR at the pinned release. Changed release files are refused,
# and a branch that was checked out stays as it is.
kn_inventree_dev_checkout() {
  local dir="$1" tag pinned commit
  tag="$(kn_inventree_release_field tag)" && pinned="$(kn_inventree_release_field commit)" &&
    commit="$(kn_inventree_release_commit "$dir" "$tag")" || return 1
  if [ "$commit" != "$pinned" ]; then
    echo "ERROR: $tag is $commit in $dir, but deploy/versions.yaml pins $pinned; update KN first" >&2
    return 1
  fi
  if [ "$(git -C "$dir" rev-parse HEAD)" != "$pinned" ]; then
    if ! git -C "$dir" diff --quiet HEAD; then
      echo "ERROR: $dir has changed files; commit or stash them first" >&2
      return 1
    fi
    git -c advice.detachedHead=false -C "$dir" checkout --quiet "$tag" || return 1
  fi
  kn_inventree_dev_release "$dir"
}

# kn_inventree_dev_save DIR: set KN_VL_ITREE_DIR in this host's .env and keep its other lines.
kn_inventree_dev_save() {
  local file="$PROJECT_ROOT/.env" work
  work="$(umask 077 && mktemp "$file.XXXXXX")" || return 1
  if [ -f "$file" ]; then
    chmod --reference="$file" "$work"
    awk '!/^(export )?KN_VL_ITREE_DIR=/' "$file" >"$work" || { rm -f "$work"; return 1; }
  fi
  printf 'KN_VL_ITREE_DIR=%q\n' "$1" >>"$work" && mv "$work" "$file"
}

# kn_inventree_dev_link [DIR]: connect KN to the vl-itree checkout DIR of this host: clone or fetch
# the pinned release, check it out, and save DIR in .env. Without DIR the configured path is used.
kn_inventree_dev_link() {
  local dir="${1:-}"
  if [ -z "$dir" ]; then
    dir="$(kn_resolve_path "${KN_VL_ITREE_DIR:-$KN_VL_ITREE_DIR_DEFAULT}")"
  elif [ "${dir#/}" = "$dir" ]; then
    echo "ERROR: VL_ITREE_DIR must be an absolute path, got '$dir'" >&2
    return 1
  fi
  kn_inventree_dev_fetch "$dir" && kn_inventree_dev_checkout "$dir" &&
    dir="$(cd "$dir" && pwd)" || return 1
  if [ -n "${1:-}" ]; then
    kn_inventree_dev_save "$dir" || return 1
    echo "Saved KN_VL_ITREE_DIR in $PROJECT_ROOT/.env"
  fi
  echo "vl-itree $(kn_inventree_release_field tag) is in $dir"
}

# kn_inventree_dev_setup [DIR]: link, prepare, start, and give KN access, on a new or a used host.
kn_inventree_dev_setup() {
  kn_inventree_dev_link "${1:-}" && kn_inventree_dev_prepare "${1:-}" &&
    kn_inventree_dev_up "${1:-}" && kn_inventree_dev_access "${1:-}" || return 1
  echo "InvenTree is at $(kn_inventree_url)"
  echo "To trust its CA in other programs on Debian or Ubuntu:"
  printf '  sudo install -m 644 %q %s\n' "$(kn_inventree_ca_file)" "$KN_INVENTREE_TRUSTED_CA"
  echo "  sudo update-ca-certificates"
}
