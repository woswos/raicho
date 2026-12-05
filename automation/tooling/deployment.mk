DEPLOYMENT_PROJECT := $(or $(RAICHO_PROJECT),$(COMPOSE_PROJECT_NAME),raicho)
DEPLOYMENT_STATE := $(or $(RAICHO_STATE_DIRECTORY),$(REPOSITORY_ROOT).raicho/$(DEPLOYMENT_PROJECT))
DEPLOYMENT_CREDENTIALS := $(DEPLOYMENT_STATE)/credentials
shell_quote = '$(subst ','\'',$(1))'
QUOTED_PROJECT := $(call shell_quote,$(DEPLOYMENT_PROJECT))
QUOTED_CREDENTIALS := $(call shell_quote,$(DEPLOYMENT_CREDENTIALS))
# The credentials directory belongs to the container user, so only its existence is visible here.
# Make's wildcard splits paths on spaces, so the shell tests the quoted path instead.
# ENROLLED and the variables that use it stay recursive, so a target sees an enrollment
# that an earlier target of the same run created.
ENROLLED = $(shell test -d $(QUOTED_CREDENTIALS) && printf enrolled)
DEPLOYMENT_COMPOSE := docker compose --progress $(PROGRESS) -p $(QUOTED_PROJECT) -f $(REPOSITORY_ROOT)compose.yaml
# strip would also squeeze repeated spaces inside the quoted path, so it covers only STEP.
DEPLOYMENT = $(if $(ENROLLED),RAICHO_CREDENTIAL_DIRECTORY=$(QUOTED_CREDENTIALS) )$(strip $(STEP))
DEPLOYED_COMPOSE = $(strip $(DEPLOYMENT_COMPOSE) $(if $(ENROLLED),-f $(REPOSITORY_ROOT)compose.credentials.yaml))
# Compose resolves the origin from the shell, a .env file, or its default, so ask the running server.
APPLICATION_ADDRESS := ORIGIN="$$($(DEPLOYMENT_COMPOSE) exec -T raicho printenv RAICHO_PUBLIC_ORIGIN)" && printf 'Raicho: %s\n' "$${ORIGIN}"
# The help guide cannot ask Docker, so it only notes the .env file that Compose loads from the repository root.
DEPLOYMENT_ENV_FILE ?= $(REPOSITORY_ROOT).env

# make clean removes every project with the acceptance marker, which a failed acceptance teardown leaves behind.
# shortcut: the raicho.acceptance label is also spelled in automation/acceptance/project_record.bash and
# automation/tooling/project_removal.bash, until a change to the label moves it to one source.
REFUSE_MARKED_PROJECT := MARKER="$$(docker volume ls --quiet --filter label=raicho.acceptance=$(QUOTED_PROJECT))" && \
    if [ -n "$${MARKER}" ]; then \
        printf '%s carries the raicho.acceptance marker volume %s_acceptance, and make clean removes such a project. Remove that volume first only if this deployment is yours.\n' \
            $(QUOTED_PROJECT) $(QUOTED_PROJECT) >&2; \
        exit 1; \
    fi

# Parallel Make starts sibling prerequisites together, so the build depends on the check instead.
# .WAIT would order siblings too, but it needs GNU Make 4.4, and Ubuntu 24.04 ships 4.3.
.PHONY: unmarked-deployment deployment-images
unmarked-deployment:
	@$(REFUSE_MARKED_PROJECT)

deployment-images: unmarked-deployment
	@$(BUILD_IMAGES)

deploy-up: deployment-images
	@$(DEPLOYMENT) $@ $(DEPLOYED_COMPOSE) up -d --wait
	@$(APPLICATION_ADDRESS)

deploy-admin: deployment-images
	@$(DEPLOYMENT) $@ $(DEPLOYED_COMPOSE) -f $(REPOSITORY_ROOT)compose.admin.yaml up -d --wait
	@$(APPLICATION_ADDRESS)
	@echo "Thunderbird desktop: http://127.0.0.1:$${RAICHO_ADMIN_PORT:-6080}/vnc.html?autoconnect=true&resize=remote"
	@echo "Thunderbird VNC: 127.0.0.1::$${RAICHO_VNC_PORT:-5900}, opened by make deploy-vnc"

deploy-restart: unmarked-deployment
	@$(STEP) $@ $(DEPLOYMENT_COMPOSE) restart$(if $(SERVICE), $(call shell_quote,$(SERVICE)))

deploy-down:
	@$(STEP) $@ $(DEPLOYMENT_COMPOSE) down

deploy-ps:
	@$(DEPLOYMENT_COMPOSE) ps

deploy-health: tooling-image
	@$(DEPLOYMENT_COMPOSE) exec -T raicho curl --silent --show-error --max-time 5 http://127.0.0.1:8080/api/status | \
	    $(RUN) -T check python3 -B -m automation.tooling.deployment_health $(RAICHO_COMMIT)

deploy-logs:
	@$(DEPLOYMENT_COMPOSE) logs --timestamps$(if $(FOLLOW), --follow)$(if $(SERVICE), $(call shell_quote,$(SERVICE)))

deploy-shell:
	@$(if $(SERVICE),,echo 'Name the service, as in make deploy-shell SERVICE=thunderbird.' >&2; exit 1)
	@$(DEPLOYMENT_COMPOSE) exec $(call shell_quote,$(SERVICE)) sh

deploy-vnc:
	@bash $(REPOSITORY_ROOT)automation/tooling/deploy_vnc.bash $(DEPLOYMENT_COMPOSE)

deploy-clean: tooling-image
	@$(QUIET_DOCKER) $(STEP) $@ bash $(REPOSITORY_ROOT)automation/tooling/deploy_clean.bash

$(filter deploy-connector-%,$(DEPLOYMENT_TARGETS)): deployment-images
	@$(QUIET_DOCKER) $(STEP) $@ bash $(REPOSITORY_ROOT)deploy/credentials/connector.bash $(@:deploy-connector-%=%)

$(filter deploy-login-%,$(DEPLOYMENT_TARGETS)): deployment-images
	@$(QUIET_DOCKER) $(STEP) $@ bash $(REPOSITORY_ROOT)deploy/credentials/login.bash $(@:deploy-login-%=%)
