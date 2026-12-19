# shellcheck shell=bash
# The vl-itree releases that KN's own stacks run. KN keeps its own clone of the manifest repository
# under $DATA_DIR/inventree-release/ and extracts a release from it. A candidate may instead come
# from a local git checkout named by VL_ITREE_SOURCE, which is only read. KN never writes, checks
# out, starts or stops a vl-itree checkout. Source common.sh and inventree.sh, and run kn_load_env
# first. Guide: docs/guide/inventree-instance.md.

# The deployable files of a vl-itree 2.x release that a stack extracts.
KN_INVENTREE_DEPLOY_FILES="Makefile make scripts docker .env.example"
# Files that a vl-itree release must have.
KN_INVENTREE_RELEASE_FILES="scripts/itree.sh scripts/lib/config.sh docker/versions.env docker/defaults.env"
# Every branch and tag of the remote, forced, because a release can be published again under the
# same tag and a plain fetch keeps the old one.
KN_INVENTREE_RELEASE_REFSPECS="+refs/heads/*:refs/heads/* +refs/tags/*:refs/tags/*"

kn_inventree_release_clone() {
  printf '%s/inventree-release/vl-itree.git\n' "$DATA_DIR"
}

# kn_inventree_release_tree DIR: refuse a directory that lacks the files of a vl-itree release.
kn_inventree_release_tree() {
  local file
  for file in $KN_INVENTREE_RELEASE_FILES; do
    if [ ! -f "$1/$file" ]; then
      echo "ERROR: $1 is not a vl-itree release (missing $file)" >&2
      return 1
    fi
  done
}

# kn_inventree_release_fetch: create KN's bare clone of the manifest repository when it is missing,
# then fetch every branch and tag into it. The only step that needs the network.
kn_inventree_release_fetch() {
  local clone repository
  clone="$(kn_inventree_release_clone)"
  repository="$(kn_inventree_release_field repository)" || return 1
  if [ ! -d "$clone" ]; then
    mkdir -p "$(dirname "$clone")" && git init --quiet --bare "$clone" || return 1
  fi
  echo "Fetching vl-itree from $repository into $clone" >&2
  # shellcheck disable=SC2086  # the refspec list splits on purpose
  git -C "$clone" fetch --quiet --force --prune "$repository" $KN_INVENTREE_RELEASE_REFSPECS || {
    echo "ERROR: could not fetch $repository into $clone" >&2
    return 1
  }
}

# kn_inventree_release_resolve REPO REF: the commit of REF in the git repository REPO, or nothing.
kn_inventree_release_resolve() {
  [ -d "$1" ] || return 0
  git -C "$1" rev-parse --verify --quiet "$2^{commit}" 2>/dev/null || true
}

# kn_inventree_release_pinned: print the pinned commit once KN's clone holds the pinned tag at it.
# The clone is fetched only when it lacks the tag or holds it at another commit.
kn_inventree_release_pinned() {
  local clone tag pinned repository commit
  clone="$(kn_inventree_release_clone)"
  tag="$(kn_inventree_release_field tag)" && pinned="$(kn_inventree_release_field commit)" &&
    repository="$(kn_inventree_release_field repository)" || return 1
  commit="$(kn_inventree_release_resolve "$clone" "refs/tags/$tag")"
  if [ "$commit" != "$pinned" ]; then
    kn_inventree_release_fetch || return 1
    commit="$(kn_inventree_release_resolve "$clone" "refs/tags/$tag")"
  fi
  if [ -z "$commit" ]; then
    echo "ERROR: $repository has no release tag $tag (deploy/versions.yaml)" >&2
    return 1
  fi
  if [ "$commit" != "$pinned" ]; then
    echo "ERROR: $tag is $commit in $repository, but deploy/versions.yaml pins $pinned" >&2
    return 1
  fi
  printf '%s\n' "$pinned"
}

# kn_inventree_release_source [SOURCE]: the repository a release is read from: KN's clone, or the
# local checkout SOURCE, which must be an absolute path to a git checkout.
kn_inventree_release_source() {
  local source="${1:-}"
  if [ -z "$source" ]; then
    kn_inventree_release_clone
    return 0
  fi
  if [ "${source#/}" = "$source" ]; then
    echo "ERROR: VL_ITREE_SOURCE must be an absolute path, got '$source'" >&2
    return 1
  fi
  # The checkout itself, not a repository that merely contains the directory.
  if [ "$(git -C "$source" rev-parse --show-toplevel 2>/dev/null)" != \
    "$(cd "$source" 2>/dev/null && pwd -P)" ]; then
    echo "ERROR: VL_ITREE_SOURCE=$source is not a git checkout" >&2
    return 1
  fi
  (cd "$source" && pwd -P)
}

# kn_inventree_release_candidate SRC REF: the commit of the candidate REF (tag, branch or commit)
# in SRC. KN's clone is fetched first, so a moved branch or tag is followed; a checkout is only read.
kn_inventree_release_candidate() {
  local src="$1" ref="$2" commit
  if [ -z "$ref" ] || [ "${ref#-}" != "$ref" ]; then
    echo "ERROR: name the candidate release: RELEASE=<tag, branch or commit of vl-itree>" >&2
    return 1
  fi
  if [ "$src" = "$(kn_inventree_release_clone)" ]; then
    kn_inventree_release_fetch || return 1
  fi
  commit="$(kn_inventree_release_resolve "$src" "$ref")"
  if [ -z "$commit" ]; then
    echo "ERROR: $src has no release $ref" >&2
    return 1
  fi
  printf '%s\n' "$commit"
}

# kn_inventree_release_extract SRC COMMIT DIR PINNED: the deployable files of COMMIT into the new
# directory DIR. With PINNED 1 the release's image pins must equal deploy/versions.yaml.
kn_inventree_release_extract() {
  # shellcheck disable=SC2086  # the file list splits on purpose
  git -C "$1" archive --format=tar "$2" -- $KN_INVENTREE_DEPLOY_FILES | tar -x -C "$3" &&
    kn_inventree_release_tree "$3" &&
    kn_inventree_supports "$3" ITREE_INSTANCE &&
    { [ "$4" != 1 ] || kn_inventree_release_pins "$3/docker/versions.env"; }
}
