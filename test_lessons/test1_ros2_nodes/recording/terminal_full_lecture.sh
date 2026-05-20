#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

pause() {
  sleep "${1:-3}"
}

section() {
  clear
  printf '\033[1;36m%s\033[0m\n' "================================================================================"
  printf '\033[1;37m%s\033[0m\n' "$1"
  printf '\033[1;36m%s\033[0m\n\n' "================================================================================"
}

say() {
  printf '\033[0;37m%s\033[0m\n' "$1"
}

cmd() {
  printf '\n\033[1;32m$ %s\033[0m\n' "$*"
  "$@"
}

show_file() {
  local title="$1"
  local file="$2"
  local from="${3:-1}"
  local to="${4:-120}"
  printf '\n\033[1;33m%s: %s\033[0m\n' "$title" "$file"
  sed -n "${from},${to}p" "$file"
}

printf '\033]0;test1_ros2_nodes_full_lecture_terminal\007'

section "ROS2 Nodes Lecture: workspace, package, nodes, topics, messages"
say "We are recording a complete, evidence-driven lesson."
say "The code has already been tested. During this recording we will inspect it,"
say "build it, run it, change topics, and verify the behavior from logs."
pause 6

section "1. Learning outcomes"
say "The lesson has five outcomes: workspace, package, nodes, topics, and messages."
pause 2
show_file "Curriculum contract" "curriculum/learning_outcomes.json" 1 120
pause 12

section "2. Workspace and package structure"
say "A ROS2 workspace groups packages under src and generated outputs under build/install/log."
say "This fixture uses one Python package named lesson_nodes_py."
pause 4
cmd pwd
pause 2
printf '\n\033[1;32m$ find ros2_ws/src/lesson_nodes_py -maxdepth 3 -type f | sort\033[0m\n'
find ros2_ws/src/lesson_nodes_py -maxdepth 3 -type f | sort
pause 10

section "3. Package metadata and executable entry points"
say "package.xml identifies the package. setup.py exposes console scripts so ros2 run can launch nodes."
pause 3
show_file "package.xml" "ros2_ws/src/lesson_nodes_py/package.xml" 1 90
pause 8
show_file "setup.py" "ros2_ws/src/lesson_nodes_py/setup.py" 1 140
pause 12

section "4. Node 1: counter_publisher"
say "This node publishes Int32 messages. The topic name, start value, step, and count are parameters."
pause 3
show_file "counter_publisher.py" "ros2_ws/src/lesson_nodes_py/lesson_nodes_py/counter_publisher.py" 1 140
pause 14

section "5. Node 2: number_transformer"
say "This node subscribes to one Int32 topic, transforms the value, and publishes another Int32."
say "The multiplier and topic names are parameters, so the same code can be reused."
pause 4
show_file "number_transformer.py" "ros2_ws/src/lesson_nodes_py/lesson_nodes_py/number_transformer.py" 1 140
pause 14

section "6. Nodes 3 and 4: status text"
say "The announcer turns numeric data into String status messages. The listener receives those strings."
pause 4
show_file "status_announcer.py" "ros2_ws/src/lesson_nodes_py/lesson_nodes_py/status_announcer.py" 1 140
pause 12
show_file "status_listener.py" "ros2_ws/src/lesson_nodes_py/lesson_nodes_py/status_listener.py" 1 120
pause 10

section "7. Diagram: node, topic, message flow"
say "The visual assets were generated before recording from the lesson plan."
say "The key idea: nodes do not call each other directly. They communicate over topics using typed messages."
pause 4
show_file "Diagram manifest" "visuals/visual_manifest.json" 1 120
pause 10
printf '\n\033[1;32m$ ls -lh visuals/*.png\033[0m\n'
ls -lh visuals/*.png
pause 8

section "8. Build the workspace"
say "Now we build the package with colcon. A successful build creates install/setup.bash."
pause 4
cmd ./scripts/build_workspace.sh
pause 8
printf "\n\033[1;32m$ sed -n '1,80p' execution/logs/build.log\033[0m\n"
sed -n '1,80p' execution/logs/build.log
pause 8

section "9. Run the default topic pipeline"
say "The default flow is:"
say "  /lesson/count -> /lesson/doubled -> /lesson/status"
say "Numeric topics use std_msgs/msg/Int32. Status uses std_msgs/msg/String."
pause 6
cmd ./scripts/run_smoke_test.sh
pause 6
show_file "counter publisher log" "execution/logs/default_counter_publisher.log" 1 80
pause 6
show_file "number transformer log" "execution/logs/default_number_transformer.log" 1 100
pause 8
show_file "status listener log" "execution/logs/default_status_listener.log" 1 80
pause 8

section "10. Change topic names without changing code"
say "Now we run the same node executables with a different topic set."
say "This demonstrates that topic names are runtime configuration, while message types remain the contract."
pause 6
show_file "topic-change script" "scripts/run_topic_change_demo.sh" 1 120
pause 12
cmd ./scripts/run_topic_change_demo.sh
pause 6
show_file "changed counter log" "execution/logs/topic_change_counter_publisher.log" 1 80
pause 5
show_file "changed transformer log" "execution/logs/topic_change_number_transformer.log" 1 90
pause 7
show_file "changed listener log" "execution/logs/topic_change_status_listener.log" 1 80
pause 7

section "11. Evidence history and QA"
say "The lesson history records build, default run, and changed-topic run as passed."
pause 3
show_file "execution history" "execution/history.jsonl" 1 80
pause 6
cmd ./scripts/validate_lesson_ready.sh
pause 4
show_file "pre-recording QA" "reports/pre_recording_qa.json" 1 180
pause 12

section "12. Recap"
say "Workspace: ros2_ws groups packages and build outputs."
say "Package: lesson_nodes_py contains metadata, node code, and executable entry points."
say "Nodes: each process has one focused job."
say "Topics: matching topic names connect publishers and subscribers."
say "Messages: Int32 and String define the shape of data moving through the graph."
pause 10

say ""
say "Complete lecture screen recording finished."
say "Next step: generate narration audio from recording/recording_script.md and assemble the polished lesson."
pause 15
