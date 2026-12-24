#!/usr/bin/env bash
# Owner helper: show how the owner helpers differ from the template and copy the template's
# version after an interactive confirmation. Local-only helpers stay.
#   make helpers-sync       (HELPERS_TEMPLATE=<git url or path>)
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SOURCE="${HELPERS_TEMPLATE:-https://github.com/volod/agent-py.git}"
PATHS=(scripts/human make/human.mk)
require_terminal helpers-sync
enter_repo_root

git fetch --quiet --depth 1 "$SOURCE" HEAD || fail "Cannot fetch $SOURCE."
# Compare only the template's files, so local-only helpers are neither shown nor touched.
FILES=()
while IFS= read -r file; do
  FILES+=("$file")
done < <(git ls-tree -r --name-only FETCH_HEAD -- "${PATHS[@]}")
((${#FILES[@]} > 0)) || fail "$SOURCE has no owner helpers."

if git diff --quiet -R FETCH_HEAD -- "${FILES[@]}"; then
  printf 'Owner helpers already match %s.\n' "$SOURCE"
  exit 0
fi
printf 'Changes the template would bring (from %s):\n\n' "$SOURCE"
git --no-pager diff -R --stat FETCH_HEAD -- "${FILES[@]}"
git diff -R FETCH_HEAD -- "${FILES[@]}"
printf '\nThe root Makefile must include make/human.mk before its other targets.\n'
confirm "Copy the template's owner helpers?" || {
  printf 'Aborted. Nothing changed.\n'
  exit 0
}
git checkout FETCH_HEAD -- "${FILES[@]}"
printf 'Copied. Review with git diff --cached, then commit.\n'
