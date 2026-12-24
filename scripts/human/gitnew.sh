#!/usr/bin/env bash
# Owner helper: update the default branch, delete local branches merged into it and start the
# next task branch, after an interactive confirmation.
#   make gitnew <slug words>         -> <prefix>-<next number>-<slug>, e.g. kn-25-compact-keys
#   make gitnew kn-30-<slug>         -> that exact name
# The prefix and number continue the newest "<PREFIX>-<N> | ..." commit and branch names.
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SLUG="$(printf '%s' "$*" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')"
[[ -n "$SLUG" ]] || fail 'A branch slug is required: make gitnew <slug words>'
require_terminal gitnew
enter_repo_root
[[ -z "$(git status --porcelain)" ]] || fail "The tree has changes. Commit or stash them first."

MAIN="$(default_branch)"
HAS_REMOTE=no
if git remote get-url origin >/dev/null 2>&1; then
  HAS_REMOTE=yes
  git fetch --quiet --prune origin || fail "git fetch origin failed."
fi
MAIN_REF="$MAIN"
[[ "$HAS_REMOTE" == no ]] || MAIN_REF="origin/$MAIN"

if [[ "$SLUG" =~ ^[a-z]+-[0-9]+(-|$) ]]; then
  BRANCH="$SLUG"
else
  IDS="$({
    git log --format=%s -n 500 "$MAIN_REF"
    git for-each-ref --format='%(refname:lstrip=-1)' refs/heads refs/remotes
  } | grep -oiE '^[a-z]+-[0-9]+' | tr '[:upper:]' '[:lower:]' || true)"
  [[ -n "$IDS" ]] || fail "No '<prefix>-<number>' history yet; name the branch: make gitnew kn-1-<slug>"
  PREFIX="$(printf '%s\n' "$IDS" | head -n 1)"
  PREFIX="${PREFIX%-*}"
  LAST="$(printf '%s\n' "$IDS" | grep "^$PREFIX-" | cut -d- -f2 | sort -n | tail -n 1)"
  BRANCH="$PREFIX-$((LAST + 1))-$SLUG"
fi
if git show-ref --quiet "refs/heads/$BRANCH"; then
  fail "Branch '$BRANCH' already exists."
fi

MERGED="$(git branch --format='%(refname:short)' --merged "$MAIN_REF" | grep -vxF "$MAIN" || true)"
printf '\nStart a new branch:\n'
printf '  Update : %s%s\n' "$MAIN" "$([[ "$HAS_REMOTE" == yes ]] && printf ' from origin (fast-forward only)')"
printf '  Delete : %s\n' "$(printf '%s' "${MERGED:-none}" | tr '\n' ' ') (merged into $MAIN)"
printf '  Create : %s\n\n' "$BRANCH"
confirm "Proceed?" || {
  printf 'Aborted. Nothing changed.\n'
  exit 0
}

git switch --quiet "$MAIN"
[[ "$HAS_REMOTE" == no ]] || git pull --quiet --ff-only origin "$MAIN"
if [[ -n "$MERGED" ]]; then
  printf '%s\n' "$MERGED" | xargs git branch --quiet -d
fi
git switch --quiet -c "$BRANCH"
printf 'On %s.\n\n' "$BRANCH"
make -s plan-status 2>/dev/null || true
