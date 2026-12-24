#!/usr/bin/env bash
# Owner helper: ask a read-only agent session a question about the project. The answer cites its
# evidence and names what to read next; the session stays open for follow-up questions.
#   make ask "<question>"   (A=claude|codex)
set -euo pipefail
# shellcheck source=scripts/human/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

QUESTION="$*"
[[ -n "${QUESTION//[[:space:]]/}" ]] || fail 'A question is required: make ask "<question>"'
require_terminal ask
enter_repo_root

PROMPT="Question from the project owner: $QUESTION

Investigate read-only and do not edit anything. I am building my own understanding of this
project, so show me the evidence rather than only a conclusion: cite file:line for each claim,
name the task records, specification sections and commits that explain why it is so, separate
verified facts from inferences, and say what you could not verify. End with the three places I
should read next and what each will show me."
start_agent "${A:-claude}" yes "$PROMPT"
