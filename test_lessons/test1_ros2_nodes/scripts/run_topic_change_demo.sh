#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/execution/logs"
HISTORY="$ROOT_DIR/execution/history.jsonl"
mkdir -p "$LOG_DIR"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-77}"

set +u
source "/opt/ros/${ROS_DISTRO:-jazzy}/setup.bash"
source "$ROOT_DIR/ros2_ws/install/setup.bash"
set -u

cleanup() {
  jobs -pr | xargs -r kill || true
}
trap cleanup EXIT

ros2 run lesson_nodes_py status_listener \
  --ros-args -p input_topic:=/lesson/temperature_status \
  > "$LOG_DIR/topic_change_status_listener.log" 2>&1 &
listener_pid=$!

ros2 run lesson_nodes_py status_announcer \
  --ros-args -p input_topic:=/lesson/temperature_scaled -p output_topic:=/lesson/temperature_status -p label:="scaled temperature" \
  > "$LOG_DIR/topic_change_status_announcer.log" 2>&1 &
announcer_pid=$!

ros2 run lesson_nodes_py number_transformer \
  --ros-args -p input_topic:=/lesson/raw_temperature -p output_topic:=/lesson/temperature_scaled -p multiplier:=10 -p offset:=0 \
  > "$LOG_DIR/topic_change_number_transformer.log" 2>&1 &
transformer_pid=$!

sleep 3

ros2 run lesson_nodes_py counter_publisher \
  --ros-args -p output_topic:=/lesson/raw_temperature -p start:=2 -p step:=2 -p max_count:=10 -p period_sec:=0.5 \
  > "$LOG_DIR/topic_change_counter_publisher.log" 2>&1

sleep 3
kill "$listener_pid" "$announcer_pid" "$transformer_pid" 2>/dev/null || true
wait "$listener_pid" "$announcer_pid" "$transformer_pid" 2>/dev/null || true

grep -q "published count=20 topic=/lesson/raw_temperature" "$LOG_DIR/topic_change_counter_publisher.log"
grep -q "published transformed=200 on /lesson/temperature_scaled" "$LOG_DIR/topic_change_number_transformer.log"
grep -q "published status='scaled temperature: 200' on /lesson/temperature_status" "$LOG_DIR/topic_change_status_announcer.log"
grep -q "heard status" "$LOG_DIR/topic_change_status_listener.log"

python3 - "$HISTORY" <<'PY'
import json
import sys
from datetime import datetime, timezone
path = sys.argv[1]
with open(path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step": "run_topic_change_demo",
        "status": "passed",
        "topics": ["/lesson/raw_temperature", "/lesson/temperature_scaled", "/lesson/temperature_status"],
        "messages": ["std_msgs/msg/Int32", "std_msgs/msg/String"]
    }) + "\n")
PY

echo "Topic-change demo passed."
