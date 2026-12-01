.DEFAULT_GOAL := help

COMPOSE_FILE := .devcontainer/docker-compose.yml
SERVICE := robot
LAUNCH_PACKAGE ?= rover_launch
LAUNCH_FILE ?= robot.launch.py

.PHONY: help build clean launch container connect format check hooks attach arm-flash

help:
	@printf '%s\n' \
		'Usage: make <target>' \
		'' \
		'Targets:' \
		'  container  Build, start, and attach to the development container' \
		'             Set CONTAINER_ARGS="-n -c" for a cacheless rebuild and recreation' \
		'  build      Build packages in src-platform and src-autonomy' \
		'  launch     Launch $${LAUNCH_PACKAGE} $${LAUNCH_FILE}' \
		'  connect    Attach to the running development container' \
		'  clean      Remove colcon build artifacts' \
		'  format     Format supported source files' \
		'  hooks      Install git hooks' \
		'  arm-flash  Compile and upload the claw firmware to the arm Uno'

build:
	./scripts/build.sh

clean:
	rm -rf build install log

launch:
	./scripts/launch.sh

container:
	./scripts/container.sh $(CONTAINER_ARGS)

connect:
	./scripts/container.sh -a

format:
	ruff format src-autonomy src-platform
	ruff check --fix src-autonomy src-platform
	shfmt -i 4 -s -w scripts/ .devcontainer/

check:
	./scripts/check_metadata.py

arm-flash:
	./scripts/arm_flash.sh

hooks:
	pre-commit install

attach:
	docker exec -it -e TERM=xterm-256color -e COLORTERM=truecolor trickfire-urc bash
