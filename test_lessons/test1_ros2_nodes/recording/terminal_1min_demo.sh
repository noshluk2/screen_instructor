#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

print_command() {
  printf '\n\033[1;36m$ %s\033[0m\n' "$*"
}

run_command() {
  print_command "$*"
  "$@"
}

clear
printf '\033]0;test1_ros2_nodes_recording_terminal\007'
printf '\033[1;32mROS2 lesson recording test: test1_ros2_nodes\033[0m\n\n'
printf 'This visible terminal is running the tested lesson flow for a one-minute recording check.\n'
printf 'Recording target: screen 2 / HDMI-0.\n'
sleep 4

run_command pwd
sleep 2

print_command "sed -n '1,80p' curriculum/learning_outcomes.json"
sed -n '1,80p' curriculum/learning_outcomes.json
sleep 5

print_command "ls -R ros2_ws/src/lesson_nodes_py | sed -n '1,80p'"
ls -R ros2_ws/src/lesson_nodes_py | sed -n '1,80p'
sleep 4

run_command ./scripts/build_workspace.sh
sleep 3

run_command ./scripts/run_smoke_test.sh
sleep 3

run_command ./scripts/run_topic_change_demo.sh
sleep 3

print_command "sed -n '1,80p' recording/storyboard.md"
sed -n '1,80p' recording/storyboard.md
sleep 8

printf '\n\033[1;32mOne-minute recording test sequence complete.\033[0m\n'
printf 'You can close this terminal after the recording stops.\n'
sleep 20
