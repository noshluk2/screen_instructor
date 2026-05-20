#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
rm -rf "$ROOT_DIR/ros2_ws/build" "$ROOT_DIR/ros2_ws/install" "$ROOT_DIR/ros2_ws/log"
rm -f "$ROOT_DIR/execution/logs"/*.log "$ROOT_DIR/execution/history.jsonl"
echo "Cleaned generated workspace outputs and execution logs."

