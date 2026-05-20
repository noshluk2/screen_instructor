#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

VIDEO_IN="$ROOT_DIR/recording/raw/test1_ros2_nodes_full_lecture.mp4"
NARRATION_TXT="$ROOT_DIR/recording/narration_full.txt"
AUDIO_DIR="$ROOT_DIR/recording/audio"
FINAL_DIR="$ROOT_DIR/recording/final"
mkdir -p "$AUDIO_DIR" "$FINAL_DIR"

EDGE_BIN="$ROOT_DIR/.tts_venv/bin/edge-tts"
EDGE_MP3="$AUDIO_DIR/narration_edge.mp3"
EDGE_SRT="$AUDIO_DIR/narration_edge.srt"
RAW_WAV="$AUDIO_DIR/narration_raw.wav"
ALIGNED_WAV="$AUDIO_DIR/narration_aligned_to_video.wav"
FINAL_MP4="$FINAL_DIR/test1_ros2_nodes_complete.mp4"
REPORT="$FINAL_DIR/complete_video_report.json"

if [[ ! -s "$VIDEO_IN" ]]; then
  echo "Missing input video: $VIDEO_IN" >&2
  exit 1
fi

if [[ ! -s "$NARRATION_TXT" ]]; then
  echo "Missing narration text: $NARRATION_TXT" >&2
  exit 1
fi

rm -f "$EDGE_MP3" "$EDGE_SRT" "$RAW_WAV" "$ALIGNED_WAV" "$FINAL_MP4" "$REPORT"

tts_engine="ffmpeg_flite"
if [[ -x "$EDGE_BIN" ]]; then
  if "$EDGE_BIN" \
    --voice en-US-GuyNeural \
    --rate=-5% \
    --file "$NARRATION_TXT" \
    --write-media "$EDGE_MP3" \
    --write-subtitles "$EDGE_SRT"; then
    ffmpeg -hide_banner -y -i "$EDGE_MP3" -ar 48000 -ac 2 "$RAW_WAV" >/dev/null 2>&1
    tts_engine="edge-tts:en-US-GuyNeural"
  else
    echo "edge-tts failed; falling back to ffmpeg flite." >&2
  fi
fi

if [[ ! -s "$RAW_WAV" ]]; then
  ffmpeg \
    -hide_banner \
    -y \
    -f lavfi \
    -i "flite=textfile='${NARRATION_TXT}':voice=rms" \
    -ar 48000 \
    -ac 2 \
    "$RAW_WAV" >/dev/null 2>&1
fi

python3 - "$VIDEO_IN" "$RAW_WAV" "$ALIGNED_WAV" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

video = Path(sys.argv[1])
audio = Path(sys.argv[2])
aligned = Path(sys.argv[3])

def duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())

video_duration = duration(video)
audio_duration = duration(audio)

if audio_duration <= video_duration:
    pad_duration = max(0.0, video_duration - audio_duration + 0.05)
    cmd = [
        "ffmpeg", "-hide_banner", "-y",
        "-i", str(audio),
        "-f", "lavfi", "-t", f"{pad_duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
        "-filter_complex", f"[0:a][1:a]concat=n=2:v=0:a=1,atrim=duration={video_duration:.3f},asetpts=N/SR/TB[a]",
        "-map", "[a]",
        "-ar", "48000",
        "-ac", "2",
        str(aligned),
    ]
else:
    speed = audio_duration / video_duration
    filters = []
    while speed > 2.0:
        filters.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5
    filters.append(f"atempo={speed:.6f}")
    cmd = [
        "ffmpeg", "-hide_banner", "-y",
        "-i", str(audio),
        "-filter:a", ",".join(filters),
        "-ar", "48000",
        "-ac", "2",
        str(aligned),
    ]

subprocess.run(cmd, check=True)
print(json.dumps({"video_duration": video_duration, "raw_audio_duration": audio_duration}, indent=2))
PY

ffmpeg \
  -hide_banner \
  -y \
  -i "$VIDEO_IN" \
  -i "$ALIGNED_WAV" \
  -map 0:v:0 \
  -map 1:a:0 \
  -c:v copy \
  -c:a aac \
  -b:a 160k \
  -shortest \
  "$FINAL_MP4" >/dev/null 2>&1

python3 - "$VIDEO_IN" "$RAW_WAV" "$ALIGNED_WAV" "$FINAL_MP4" "$REPORT" "$tts_engine" <<'PY'
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

video_in = Path(sys.argv[1])
raw_wav = Path(sys.argv[2])
aligned_wav = Path(sys.argv[3])
final_mp4 = Path(sys.argv[4])
report = Path(sys.argv[5])
engine = sys.argv[6]

def probe_format(path: Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)["format"]

def probe_streams(path: Path) -> list[dict]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=index,codec_type,codec_name,width,height,avg_frame_rate,duration", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout).get("streams", [])

data = {
    "lesson_id": "test1_ros2_nodes",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "tts_engine": engine,
    "inputs": {
        "video": str(video_in.relative_to(video_in.parents[2])),
        "narration_text": "recording/narration_full.txt",
    },
    "artifacts": {
        "raw_audio_wav": str(raw_wav.relative_to(video_in.parents[2])),
        "aligned_audio_wav": str(aligned_wav.relative_to(video_in.parents[2])),
        "final_video": str(final_mp4.relative_to(video_in.parents[2])),
    },
    "source_video_format": probe_format(video_in),
    "raw_audio_format": probe_format(raw_wav),
    "aligned_audio_format": probe_format(aligned_wav),
    "final_video_format": probe_format(final_mp4),
    "final_streams": probe_streams(final_mp4),
}

report.write_text(json.dumps(data, indent=2), encoding="utf-8")
print(json.dumps({
    "final_video": str(final_mp4),
    "duration": data["final_video_format"].get("duration"),
    "size": data["final_video_format"].get("size"),
    "tts_engine": engine,
    "report": str(report),
}, indent=2))
PY
