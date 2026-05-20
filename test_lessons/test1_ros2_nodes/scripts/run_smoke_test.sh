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
  --ros-args -p input_topic:=/lesson/status \
  > "$LOG_DIR/default_status_listener.log" 2>&1 &
listener_pid=$!

ros2 run lesson_nodes_py status_announcer \
  --ros-args -p input_topic:=/lesson/doubled -p output_topic:=/lesson/status -p label:="doubled value" \
  > "$LOG_DIR/default_status_announcer.log" 2>&1 &
announcer_pid=$!

ros2 run lesson_nodes_py number_transformer \
  --ros-args -p input_topic:=/lesson/count -p output_topic:=/lesson/doubled -p multiplier:=2 -p offset:=0 \
  > "$LOG_DIR/default_number_transformer.log" 2>&1 &
transformer_pid=$!

sleep 3

ros2 run lesson_nodes_py counter_publisher \
  --ros-args -p output_topic:=/lesson/count -p start:=1 -p step:=1 -p max_count:=20 -p period_sec:=0.5 \
  > "$LOG_DIR/default_counter_publisher.log" 2>&1

sleep 3
kill "$listener_pid" "$announcer_pid" "$transformer_pid" 2>/dev/null || true
wait "$listener_pid" "$announcer_pid" "$transformer_pid" 2>/dev/null || true

grep -q "published count=20 topic=/lesson/count" "$LOG_DIR/default_counter_publisher.log"
grep -q "published transformed=40 on /lesson/doubled" "$LOG_DIR/default_number_transformer.log"
grep -q "published status='doubled value: 40' on /lesson/status" "$LOG_DIR/default_status_announcer.log"
grep -q "heard status" "$LOG_DIR/default_status_listener.log"

python3 - "$HISTORY" <<'PY'
import json
import sys
from datetime import datetime, timezone
path = sys.argv[1]
with open(path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step": "run_smoke_test",
        "status": "passed",
        "topics": ["/lesson/count", "/lesson/doubled", "/lesson/status"],
        "messages": ["std_msgs/msg/Int32", "std_msgs/msg/String"]
    }) + "\n")
PY

echo "Default topic smoke test passed."
