# Owner helpers in scripts/human/; the development guide describes them. Interactive helpers ask
# before any outward action and refuse to run without a terminal, so agents cannot start them.
# The root Makefile includes this file first and defines nothing else when HUMAN_MODE is set.
##@ Owner Helpers

HUMAN := $(PROJECT_ROOT)/scripts/human
# Helpers whose words after the goal are arguments, not targets: make gitct "<task>".
HUMAN_ARG_GOALS := gitct gitnew trace ask
HUMAN_MODE := $(filter $(HUMAN_ARG_GOALS),$(firstword $(MAKECMDGOALS)))
HUMAN_WORDS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
human_quote = '$(subst ','\'',$1)'
# Make keeps each quoted argument as one goal. A single goal reaches the helper as one argument;
# several goals reach it as several arguments, which gitct treats differently.
human_single = $(if $(subst x$(strip $1)x,,x$(HUMAN_WORDS)x),,single)
human_args = $(if $(call human_single,$1),$(call human_quote,$(HUMAN_WORDS)),$(call \
	human_quote,$(firstword $(HUMAN_WORDS))) $(call \
	human_quote,$(wordlist 2,$(words $(HUMAN_WORDS)),$(HUMAN_WORDS))))

ifeq ($(HUMAN_MODE),)
.PHONY: gitnew agent ask trace review gitct helpers-sync

gitnew: ## Update main, delete merged branches, start <prefix>-<next>-<slug>: make gitnew <slug>
	@"$(HUMAN)/gitnew.sh"

agent: ## Start an agent session on the next plan task; it stays open (A=claude|codex L=agent|human)
	@"$(HUMAN)/agent.sh"

ask: ## Ask a read-only agent session with cited evidence: make ask "<question>" (A=claude|codex)
	@"$(HUMAN)/ask.sh"

trace: ## Show where a task, file, symbol or phrase appears and its commits: make trace <term> (N=15)
	@"$(HUMAN)/trace.sh"

review: ## Map branch changes by area, size, dependencies, records and plan tasks (BASE=<rev>)
	@"$(HUMAN)/review.sh"

gitct: ## Commit all and push: make gitct "<task>" (implemented <task>) or make gitct <verb> <words>
	@"$(HUMAN)/gitct.sh" "$$M"

helpers-sync: ## Show and copy newer owner helpers from the template (HELPERS_TEMPLATE=<url|path>)
	@"$(HUMAN)/helpers-sync.sh"
else
.NOTPARALLEL:
.PHONY: $(HUMAN_MODE)
# Without arguments the helper prints its usage; gitct also accepts M="<task name>".
$(HUMAN_MODE):
	@$(if $(HUMAN_WORDS),:,"$(HUMAN)/$(HUMAN_MODE).sh" $(if $(filter gitct,$(HUMAN_MODE)),"$$M"))

# The first argument goal runs the helper once; the others do nothing.
%::
	@$(if $(HUMAN_RAN),:,$(eval HUMAN_RAN := 1)"$(HUMAN)/$(HUMAN_MODE).sh" $(call human_args,$@))
endif
