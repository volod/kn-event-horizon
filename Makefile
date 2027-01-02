# KN Event Horizon developer entrypoints. Targets live in make/*.mk, grouped by their `##@` sections;
# `make help` lists them in include order. Put a new target into the file of its section.
SHELL := /bin/bash
PROJECT_ROOT := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))

.DEFAULT_GOAL := help

# Owner helpers come first: in their argument mode (HUMAN_MODE) no other target may exist.
include $(PROJECT_ROOT)/make/human.mk
ifeq ($(HUMAN_MODE),)
include $(PROJECT_ROOT)/make/config.mk
include $(PROJECT_ROOT)/make/gates.mk
include $(PROJECT_ROOT)/make/env.mk
include $(PROJECT_ROOT)/make/checks.mk
include $(PROJECT_ROOT)/make/tests.mk
include $(PROJECT_ROOT)/make/docs.mk
include $(PROJECT_ROOT)/make/contracts.mk
include $(PROJECT_ROOT)/make/database.mk
include $(PROJECT_ROOT)/make/superset.mk
include $(PROJECT_ROOT)/make/sources.mk
include $(PROJECT_ROOT)/make/inventree.mk

##@ General
.PHONY: help
help: ## List available targets
	@awk -f "$(PROJECT_ROOT)/make/help.awk" $(MAKEFILE_LIST)
endif
