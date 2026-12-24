#!/usr/bin/env bash
# Owner helper: stage the whole tree, commit and push the branch after an interactive
# confirmation, then print the pull request link. Agents never run it.
#   make gitct "<task name>"     -> "<PREFIX> | implemented <task name>"
#   make gitct <verb> <words>    -> "<PREFIX> | <verb> <words>"
# The script takes the same arguments: one is a task name, several are the message as typed.
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

if (($# > 1)); then
  SUMMARY="$*"
else
  SUMMARY="implemented ${1:-}"
fi
TEXT="$*"
REMOTE="${GITCT_REMOTE:-origin}"

[[ -n "${TEXT//[[:space:]]/}" ]] || fail 'A message is required: make gitct "<task name>"'
require_terminal gitct
enter_repo_root

BRANCH="$(git branch --show-current)"
[[ -n "$BRANCH" ]] || fail "HEAD is detached. Check out a named branch first."

# The commit prefix is the upper-case <prefix>-<number> that starts the branch leaf:
# kn-21-slug and feature/kn-21-slug both give KN-21.
LEAF="${BRANCH##*/}"
[[ "$LEAF" =~ ^([a-zA-Z]+-[0-9]+)(-|$) ]] ||
  fail "Branch '$BRANCH' does not start with '<prefix>-<number>' (e.g. kn-21-slug)."
PREFIX="$(printf '%s' "${BASH_REMATCH[1]}" | tr '[:lower:]' '[:upper:]')"

git add --all
if git diff --cached --quiet; then
  fail "No changes to commit on branch '$BRANCH'."
fi
git diff --cached --check || fail "Whitespace errors above; fix them and retry."

MESSAGE="$PREFIX | $SUMMARY"
printf '\nReady to commit and push:\n'
printf '  Branch : %s\n  Commit : %s\n  Remote : %s/%s\n' "$BRANCH" "$MESSAGE" "$REMOTE" "$BRANCH"
printf '  Staged changes:\n'
git diff --cached --name-status | sed 's/^/    /'
printf '\n'

if ! confirm "Proceed with commit and push?"; then
  printf 'Aborted. Changes remain staged on branch %s.\n' "$BRANCH"
  exit 0
fi

git commit --quiet -m "$MESSAGE"
git push --set-upstream "$REMOTE" "$BRANCH"
printf '\nPushed %s (%s) to %s/%s\n' "$(git rev-parse --short HEAD)" "$MESSAGE" "$REMOTE" "$BRANCH"
URL="$(github_url "$REMOTE")"
if [[ -n "$URL" ]]; then
  printf 'Pull request: %s/compare/%s...%s?expand=1\n' "$URL" "$(default_branch)" "$BRANCH"
fi
