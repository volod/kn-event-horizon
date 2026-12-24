#!/usr/bin/env bash
# Owner helper: start an interactive agent session on the next ready plan task. The session stays
# open after the task, so you can continue it with full context.
#   make agent              claude on the next agent task
#   make agent A=codex L=human
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CLI="${A:-claude}"
LANE="${L:-agent}"
require_terminal agent
check_agent "$CLI"
enter_repo_root
PROMPT="$(make -s --no-print-directory plan-prompt LANE="$LANE" 2>/dev/null)" ||
  fail "No ready $LANE task; see make plan-status."
printf 'Starting %s: %s\n' "$CLI" "$PROMPT"
start_agent "$CLI" no "$PROMPT"
