#!/usr/bin/env bash
# Owner helper: map what changed on this branch so you know where to start reading. It reports
# facts, not a verdict.
#   make review             since the branch left the default branch
#   make review BASE=<rev>
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SIZE_LIMIT=250
enter_repo_root
BASE="${BASE:-$(git merge-base HEAD "$(default_branch)")}" || fail "Cannot find the branch start."
UNTRACKED="$(git ls-files --others --exclude-standard)"

printf '== Branch %s since %s\n' "$(git branch --show-current)" "$(git rev-parse --short "$BASE")"
git log --format='  %h %s' "$BASE..HEAD"
printf '  uncommitted paths: %s\n' "$(git status --porcelain | wc -l | tr -d ' ')"

printf '\n== Changed files by area (files, +lines, -lines)\n'
{
  git diff --numstat "$BASE"
  if [[ -n "$UNTRACKED" ]]; then
    while IFS= read -r file; do
      printf '%s\t0\t%s\n' "$(wc -l <"$file" | tr -d ' ')" "$file"
    done <<<"$UNTRACKED"
  fi
} | awk -F '\t' '{
  n = split($3, part, "/")
  key = (n >= 4 && part[1] == "src") ? part[1] "/" part[2] "/" part[3] : (n >= 3 ? part[1] "/" part[2] : part[1])
  files[key]++; added[key] += ($1 == "-" ? 0 : $1); removed[key] += ($2 == "-" ? 0 : $2)
} END { for (key in files) printf "  %-48s %4d  +%-7d -%d\n", key, files[key], added[key], removed[key] }' | sort

printf '\n== New files\n'
{
  git diff --name-only --diff-filter=A "$BASE"
  printf '%s\n' "$UNTRACKED"
} | sed '/^$/d; s/^/  /'

printf '\n== Changed code files over %s lines\n' "$SIZE_LIMIT"
{
  git diff --name-only --diff-filter=AM "$BASE"
  printf '%s\n' "$UNTRACKED"
} | { grep -E '\.(py|sh)$' || true; } | while IFS= read -r file; do
  lines="$(wc -l <"$file" | tr -d ' ')"
  if ((lines > SIZE_LIMIT)); then
    printf '  %s (%s)\n' "$file" "$lines"
  fi
done

printf '\n== Dependencies\n'
git diff "$BASE" -- pyproject.toml | grep -E '^[+-][^+-]' | sed 's/^/  pyproject.toml /' || true
git diff "$BASE" -- uv.lock | grep -E '^[+-]name = ' | sed 's/^/  uv.lock /' || true

printf '\n== Added TODO, FIXME and XXX lines\n'
git diff -U0 "$BASE" | awk '/^\+\+\+ b\// { file = substr($0, 7) } /^\+[^+].*(TODO|FIXME|XXX)/ { print "  " file ": " substr($0, 2) }'
if [[ -n "$UNTRACKED" ]]; then
  printf '%s\n' "$UNTRACKED" | xargs grep -nE 'TODO|FIXME|XXX' 2>/dev/null | sed 's/^/  /' || true
fi

printf '\n== Task records added or changed\n'
{
  git diff --name-only "$BASE" -- docs/impl/records
  printf '%s\n' "$UNTRACKED" | grep '^docs/impl/records/' || true
} | { grep -E '/[0-9]{4}-' || true; } | sort -u | while IFS= read -r record; do
  printf '  %s\n' "$record"
  # Records state "Status: open|accepted ..." and the review verdict; the last verdict is final.
  { grep -m 1 -E '^Status:' "$record" || printf 'Status: not stated\n'; } | cut -c 1-140 | sed 's/^/    /'
  { grep -iE 'verdict' "$record" || true; } | tail -n 1 | cut -c 1-140 | sed 's/^/    /'
done

printf '\n== Plan\n'
make -s --no-print-directory plan-diff BASE="$BASE" | sed 's/^/  /'
