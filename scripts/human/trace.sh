#!/usr/bin/env bash
# Owner helper: show where something appears, so you can follow its trail yourself. Give a task ID,
# file, symbol, error code or phrase; it lists matching lines by area and the commits behind them.
#   make trace <term>       (N=<lines per area>, default 15)
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

TERM_TEXT="$*"
LIMIT="${N:-15}"
WIDTH=160
[[ -n "${TERM_TEXT//[[:space:]]/}" ]] || fail 'A term is required: make trace <task-id|path|symbol|text>'
enter_repo_root

area() {
  local title="$1" matches count
  shift
  matches="$(git grep -n -I -F --untracked -e "$TERM_TEXT" -- "$@" 2>/dev/null || true)"
  [[ -n "$matches" ]] || return 0
  count="$(printf '%s\n' "$matches" | wc -l | tr -d ' ')"
  printf '\n== %s (%s)\n' "$title" "$count"
  printf '%s\n' "$matches" | head -n "$LIMIT" | cut -c "1-$WIDTH"
  if ((count > LIMIT)); then
    printf '... %s more\n' "$((count - LIMIT))"
  fi
}

printf 'Trace: %s\n' "$TERM_TEXT"
if grep -qE "^#### ${TERM_TEXT}( \\(optional\\))?$" docs/impl/plan.md 2>/dev/null; then
  printf 'Open plan task: make plan-task TASK=%s\n' "$TERM_TEXT"
fi
area "Plan" docs/impl/plan.md
area "Task records" docs/impl/records
area "Specification" docs/design
area "Current state" 'docs/impl/current*'
area "Other documentation" '*.md' ':(exclude)docs/impl/plan.md' ':(exclude)docs/impl/records' \
  ':(exclude)docs/design' ':(exclude)docs/impl/current*'
area "Code" src scripts make Makefile
area "Tests" tests

printf '\n== History\n'
if [[ -e "$TERM_TEXT" ]]; then
  git log --follow --date=short --format='%h %ad %s' -n "$LIMIT" -- "$TERM_TEXT"
else
  git log -S "$TERM_TEXT" --date=short --format='%h %ad %s' -n "$LIMIT"
fi
