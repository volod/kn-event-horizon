#!/usr/bin/env bash
# Shared by the owner helpers in this directory. Source it; do not execute it.

fail() {
  printf 'ERROR: %s\n' "$1" >&2
  exit 1
}

require_terminal() {
  [[ -t 0 ]] || fail "$1 is interactive; run it from a terminal."
}

enter_repo_root() {
  local root
  root="$(git rev-parse --show-toplevel 2>/dev/null)" || fail "Not inside a Git repository."
  cd "$root" || exit 1
}

# The branch that origin/HEAD names, or main.
default_branch() {
  local ref
  if ref="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null)"; then
    printf '%s\n' "${ref#origin/}"
  else
    printf 'main\n'
  fi
}

# Ask a yes/no question that defaults to yes.
confirm() {
  local answer
  read -r -p "$1 [Y/n]: " answer
  case "$(printf '%s' "${answer:-Y}" | tr '[:upper:]' '[:lower:]')" in
    y | yes) return 0 ;;
    n | no) return 1 ;;
    *) fail "Invalid answer '$answer'. Expected y, yes, n or no." ;;
  esac
}

# The https address of a GitHub remote, or nothing for another host.
github_url() {
  local url path
  url="$(git remote get-url "$1" 2>/dev/null)" || return 0
  case "$url" in
    git@github.com:*) path="${url#git@github.com:}" ;;
    ssh://git@github.com/*) path="${url#ssh://git@github.com/}" ;;
    https://github.com/*) path="${url#https://github.com/}" ;;
    *) return 0 ;;
  esac
  printf 'https://github.com/%s\n' "${path%.git}"
}

check_agent() {
  case "$1" in
    claude | codex) ;;
    *) fail "A must be claude or codex, not '$1'." ;;
  esac
  command -v "$1" >/dev/null 2>&1 || fail "$1 is not installed."
}

# Start an agent CLI interactively, so the session stays open for follow-up.
# Usage: start_agent <claude|codex> <read-only: yes|no> <prompt>
start_agent() {
  local cli="$1" read_only="$2" prompt="$3"
  check_agent "$cli"
  case "$cli:$read_only" in
    claude:no) exec claude "$prompt" ;;
    claude:yes) exec claude --permission-mode plan "$prompt" ;;
    codex:no) exec codex "$prompt" ;;
    codex:yes) exec codex --sandbox read-only "$prompt" ;;
  esac
}
