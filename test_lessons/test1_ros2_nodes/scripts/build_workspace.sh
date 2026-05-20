#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/execution/logs"
HISTORY="$ROOT_DIR/execution/history.jsonl"
mkdir -p "$LOG_DIR"

set +u
source "/opt/ros/${ROS_DISTRO:-jazzy}/setup.bash"
set -u

{
  echo "== build_workspace =="
  echo "root=$ROOT_DIR"
  echo "ros_distro=${ROS_DISTRO:-jazzy}"
  cd "$ROOT_DIR/ros2_ws"
  colcon build --packages-select lesson_nodes_py --symlink-install
} 2>&1 | tee "$LOG_DIR/build.log"

python3 - "$HISTORY" <<'PY'
import json
import sys
from datetime import datetime, timezone
path = sys.argv[1]
with open(path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step": "build_workspace",
        "status": "passed",
        "log": "execution/logs/build.log"
    }) + "\n")
PY
