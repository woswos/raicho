REPOSITORY_ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))

QUALITY_TARGETS := lint-bash lint-python lint-javascript lint-typescript lint-rust lint-sql lint-markdown \
    lint-spelling lint-workflows format format-bash format-python format-javascript format-rust format-sql format-markdown \
    format-check format-check-bash format-check-python format-check-javascript format-check-rust \
    format-check-sql format-check-markdown format-spelling typecheck
APPLICATION_TARGETS := build-server build-web build-extension test-server test-web test-extension test-mailprobe \
    benchmark
PROTOCOL_TARGETS := generate-protocol check-protocol test-protocol
CONTAINER_TARGETS := test lint generate lint-repo lint-pr test-python test-tooling coverage \
    check-patch-coverage audit $(QUALITY_TARGETS) $(APPLICATION_TARGETS) $(PROTOCOL_TARGETS)
WRITING_TARGETS := format format-bash format-python format-javascript format-rust format-sql format-markdown \
    format-spelling generate generate-protocol
DEPLOYMENT_TARGETS := deploy-up deploy-admin deploy-restart deploy-down deploy-ps deploy-health \
    deploy-logs deploy-shell deploy-vnc deploy-clean \
    $(addprefix deploy-connector-,init rotate verify status revoke reactivate) \
    $(addprefix deploy-login-,init reset revoke status)
HOST_TARGETS := images acceptance acceptance-runtime acceptance-connector acceptance-credentials \
    acceptance-browsing acceptance-mail shell clean mrproper pr-status pr-wait-ci pr-wait-coderabbit pr-wait-kilo \
    $(DEPLOYMENT_TARGETS)

ifneq ($(findstring xterm,${TERM}),)
    override COLOR_RED := $(shell tput -Txterm setaf 1)
    override COLOR_GREEN := $(shell tput -Txterm setaf 2)
    override COLOR_YELLOW := $(shell tput -Txterm setaf 3)
    override COLOR_BLUE := $(shell tput -Txterm setaf 4)
    override COLOR_CYAN := $(shell tput -Txterm setaf 6)
    override COLOR_RESET := $(shell tput -Txterm sgr0)
else
    override COLOR_RED :=
    override COLOR_GREEN :=
    override COLOR_YELLOW :=
    override COLOR_BLUE :=
    override COLOR_CYAN :=
    override COLOR_RESET :=
endif
export COLOR_RED COLOR_GREEN COLOR_YELLOW COLOR_BLUE COLOR_CYAN COLOR_RESET
STEP := bash $(REPOSITORY_ROOT)automation/tooling/step.bash

.DEFAULT_GOAL := help
.PHONY: help $(CONTAINER_TARGETS) $(HOST_TARGETS)

# Only the host loads deployment.mk, so the container's guide leaves out the selected deployment.
help:
	@DEPLOYMENT_PROJECT=$(QUOTED_PROJECT) DEPLOYMENT_STATE=$(call shell_quote,$(DEPLOYMENT_STATE)) \
	    DEPLOYMENT_ENROLLED='$(ENROLLED)' DEPLOYMENT_ENV_FILE=$(call shell_quote,$(DEPLOYMENT_ENV_FILE)) \
	    bash $(REPOSITORY_ROOT)automation/tooling/help.bash

ifdef RAICHO_TOOLING_CONTAINER
include $(REPOSITORY_ROOT)automation/tooling/container.mk
else
include $(REPOSITORY_ROOT)automation/tooling/host.mk
endif
