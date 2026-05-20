#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW_DIR="$ROOT_DIR/recording/raw"
LOG_DIR="$ROOT_DIR/recording/logs"
mkdir -p "$RAW_DIR" "$LOG_DIR"

TITLE="test1_ros2_nodes_full_lecture_terminal"
OUTPUT="$RAW_DIR/test1_ros2_nodes_full_lecture.mp4"
FFMPEG_LOG="$LOG_DIR/test1_ros2_nodes_full_lecture_ffmpeg.log"
RUN_LOG="$LOG_DIR/test1_ros2_nodes_full_lecture_run.log"

DISPLAY_VALUE="${DISPLAY:-:1}"
SCREEN_X=1920
SCREEN_Y=0
SCREEN_W=1920
SCREEN_H=1080
FPS=30
DURATION="${RECORDING_DURATION_SEC:-420}"

if command -v xrandr >/dev/null 2>&1; then
  geometry="$(xrandr --query | awk '/^HDMI-0 connected/ {print $3; exit}')"
  if [[ "$geometry" =~ ^([0-9]+)x([0-9]+)\+([0-9]+)\+([0-9]+)$ ]]; then
    SCREEN_W="${BASH_REMATCH[1]}"
    SCREEN_H="${BASH_REMATCH[2]}"
    SCREEN_X="${BASH_REMATCH[3]}"
    SCREEN_Y="${BASH_REMATCH[4]}"
  fi
fi

rm -f "$OUTPUT" "$FFMPEG_LOG" "$RUN_LOG"

{
  echo "recording_display=$DISPLAY_VALUE"
  echo "recording_region=${SCREEN_W}x${SCREEN_H}+${SCREEN_X},${SCREEN_Y}"
  echo "duration_sec=$DURATION"
  echo "output=$OUTPUT"
} | tee -a "$RUN_LOG"

gnome-terminal \
  --title="$TITLE" \
  --geometry=102x28+80+80 \
  -- bash -lc "'$ROOT_DIR/recording/terminal_full_lecture.sh'; exec bash" &

sleep 2

if command -v xdotool >/dev/null 2>&1; then
  window_id="$(xdotool search --sync --name "$TITLE" | tail -n 1 || true)"
  if [[ -n "${window_id:-}" ]]; then
    xdotool windowsize "$window_id" 1280 760 || true
    xdotool windowmove "$window_id" "$((SCREEN_X + 120))" "$((SCREEN_Y + 120))" || true
    xdotool windowactivate "$window_id" || true
  fi
fi

sleep 1

ffmpeg \
  -hide_banner \
  -y \
  -f x11grab \
  -video_size "${SCREEN_W}x${SCREEN_H}" \
  -framerate "$FPS" \
  -i "${DISPLAY_VALUE}+${SCREEN_X},${SCREEN_Y}" \
  -t "$DURATION" \
  -vf "format=yuv420p" \
  -c:v libx264 \
  -preset veryfast \
  -crf 23 \
  "$OUTPUT" \
  > "$FFMPEG_LOG" 2>&1

if command -v ffprobe >/dev/null 2>&1; then
  ffprobe -v error -show_entries format=duration,size -of json "$OUTPUT" | tee -a "$RUN_LOG"
fi

echo "full_recording_complete=true" | tee -a "$RUN_LOG"
