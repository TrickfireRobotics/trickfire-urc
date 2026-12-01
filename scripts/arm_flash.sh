#!/usr/bin/env bash

# Usage: ./scripts/arm_flash.sh
#   ARM_CLAW_PORT  Serial port the claw's Uno is attached to (default: its by-id path)

set -eo pipefail
cd "$(dirname "$0")/.."

readonly sketch_dir="src-platform/arm/firmware/claw"
readonly fqbn="arduino:avr:uno"
readonly default_port="/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_950383033313511080F1-if00"
readonly port="${ARM_CLAW_PORT:-$default_port}"

arduino-cli compile --fqbn "$fqbn" "$sketch_dir"
arduino-cli upload --fqbn "$fqbn" --port "$port" "$sketch_dir"
