from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from screen_instructor.config import load_all_configs
from screen_instructor.paths import RunPaths, build_run_paths, discover_repo_root, ensure_run_directories
from screen_instructor.runtime import probe_json, run_command
from screen_instructor.storage import initialize_database


@dataclass(slots=True)
class SourceInputs:
    workspace_folder: Path | None = None
    terminal_log: Path | None = None
    course_outline: Path | None = None
    rosbag: Path | None = None
    rviz_config: Path | None = None
    gazebo_log: Path | None = None
    voice_ref_audio: Path | None = None
    voice_ref_text: Path | None = None
    generate_voice: bool = False

    def to_dict(self) -> dict[str, str | bool | None]:
        result: dict[str, str | bool | None] = {}
        for key, value in asdict(self).items():
            result[key] = str(value.resolve()) if isinstance(value, Path) else value
        return result


@dataclass(slots=True)
class StageContext:
    repo_root: Path
    config: dict[str, Any]
    run_paths: RunPaths
    database_path: Path
    source_inputs: SourceInputs


def build_stage_context(start: Path, run_id: str, source_inputs: SourceInputs | None = None) -> StageContext:
    repo_root = discover_repo_root(start)
    config = load_all_configs(repo_root)
    workspace_dir = config["project"]["workspace_dir"]
    run_paths = build_run_paths(repo_root, run_id, workspace_dir=workspace_dir)
    ensure_run_directories(run_paths)
    database_path = repo_root / config["project"]["database_path"]
    initialize_database(database_path)
    return StageContext(
        repo_root=repo_root,
        config=config,
        run_paths=run_paths,
        database_path=database_path,
        source_inputs=source_inputs or SourceInputs(),
    )


def parse_fps(raw_rate: str | None) -> float:
    if not raw_rate:
        return 0.0
    if "/" in raw_rate:
        numerator, denominator = raw_rate.split("/", 1)
        if float(denominator) == 0:
            return 0.0
        return float(numerator) / float(denominator)
    return float(raw_rate)


def probe_video(video_path: Path, ffprobe_bin: str) -> dict[str, Any]:
    return probe_json(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=index,codec_type,width,height,avg_frame_rate,nb_frames",
            "-print_format",
            "json",
            str(video_path),
        ]
    )


def probe_image_dimensions(image_path: Path, ffprobe_bin: str) -> tuple[int, int]:
    payload = probe_json(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=width,height",
            "-print_format",
            "json",
            str(image_path),
        ]
    )
    streams = payload.get("streams", [])
    if not streams:
        raise ValueError(f"Unable to probe image dimensions for {image_path}")
    stream = streams[0]
    return int(stream["width"]), int(stream["height"])


def generate_time_windows(duration: float, window_seconds: float) -> list[tuple[float, float]]:
    windows: list[tuple[float, float]] = []
    cursor = 0.0
    while cursor < duration:
        end = min(duration, cursor + window_seconds)
        windows.append((cursor, end))
        cursor = end
    return windows


def distribute_timestamps(start: float, end: float, interval: float, max_frames: int) -> list[float]:
    if end <= start:
        return [start]
    timestamps = [start]
    cursor = start + interval
    while cursor < end and len(timestamps) < max_frames:
        timestamps.append(cursor)
        cursor += interval
    final_timestamp = max(start, end - 0.05)
    if not math.isclose(timestamps[-1], final_timestamp, abs_tol=0.2) and len(timestamps) < max_frames:
        timestamps.append(final_timestamp)
    return sorted({round(item, 3) for item in timestamps})


def extract_frame(video_path: Path, timestamp: float, output_path: Path, ffmpeg_bin: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{timestamp:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(output_path),
        ]
    )


def crop_image(image_path: Path, output_path: Path, x: int, y: int, width: int, height: int, ffmpeg_bin: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(image_path),
            "-vf",
            f"crop={width}:{height}:{x}:{y}",
            "-frames:v",
            "1",
            str(output_path),
        ]
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def find_filename_hint(text: str) -> str | None:
    match = re.search(r"\b[\w./-]+\.(?:cpp|hpp|cc|c|py|h|json|yaml|yml|launch\.py)\b", text)
    return match.group(0) if match else None
