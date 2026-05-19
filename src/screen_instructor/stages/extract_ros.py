from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from screen_instructor.artifacts import load_manifest, load_source_bundle, load_terminal_commands
from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.schemas import RosSnapshot
from screen_instructor.storage import record_artifact

from .common import StageContext


TOPIC_PATTERN = re.compile(r"(?<!\w)/(?:[A-Za-z0-9_]+/?)+")
FRAME_PATTERN = re.compile(r"\b(?:map|odom|base_link|base_footprint|laser|camera_link|world)\b")


def _unique_matches(pattern: re.Pattern[str], text: str) -> list[str]:
    return sorted({match.group(0).rstrip(":,") for match in pattern.finditer(text)})


def _bag_info(ros2_bin: str, rosbag: Path, timeout: int) -> tuple[str, str | None]:
    if shutil.which(ros2_bin) is None:
        return "", f"{ros2_bin} not found"
    completed = subprocess.run(
        [ros2_bin, "bag", "info", str(rosbag)],
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    if completed.returncode != 0:
        return "", completed.stderr.strip() or f"ros2 bag info failed with {completed.returncode}"
    return completed.stdout, None


def _parse_rviz_config(path: Path | None) -> dict[str, object]:
    if not path or not path.exists():
        return {
            "provided": bool(path),
            "exists": False,
            "fixed_frame": None,
            "displays": [],
            "topics": [],
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    fixed_frame_match = re.search(r"Fixed Frame:\s*([^\n]+)", text)
    displays = re.findall(r"Class:\s*rviz[^/\n]*/([A-Za-z0-9_:]+)|Name:\s*([A-Za-z0-9_ /-]+)", text)
    flat_displays = sorted({item for pair in displays for item in pair if item.strip()})
    return {
        "provided": True,
        "exists": True,
        "path": str(path),
        "fixed_frame": fixed_frame_match.group(1).strip() if fixed_frame_match else None,
        "displays": flat_displays[:50],
        "topics": _unique_matches(TOPIC_PATTERN, text),
    }


def _parse_gazebo_log(path: Path | None) -> dict[str, object]:
    if not path or not path.exists():
        return {
            "provided": bool(path),
            "exists": False,
            "models": [],
            "worlds": [],
            "errors": [],
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    errors = [line.strip() for line in text.splitlines() if re.search(r"\b(error|failed|exception)\b", line, re.IGNORECASE)]
    models = sorted(set(re.findall(r"(?:model|Model)\s+\[?([A-Za-z0-9_./-]+)\]?", text)))[:50]
    worlds = sorted(set(re.findall(r"([A-Za-z0-9_./-]+\.world)", text)))[:20]
    return {
        "provided": True,
        "exists": True,
        "path": str(path),
        "models": models,
        "worlds": worlds,
        "errors": errors[:50],
    }


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    bundle = load_source_bundle(context.run_paths.source_bundle_path)
    commands = load_terminal_commands(context.run_paths.terminal_commands_path)
    ros_config = context.config["ros"]

    command_text = "\n".join(f"{command.command}\n{command.output_excerpt}" for command in commands)
    snapshots: list[RosSnapshot] = []
    notes: list[str] = []

    terminal_topics = _unique_matches(TOPIC_PATTERN, command_text)
    terminal_frames = _unique_matches(FRAME_PATTERN, command_text)
    if terminal_topics or terminal_frames:
        snapshots.append(
            RosSnapshot(
                snapshot_id="ros_00001",
                source="terminal_log",
                topics=terminal_topics,
                frames=terminal_frames,
                summary="ROS-like names were extracted from terminal commands and output.",
                evidence_path=str(context.run_paths.terminal_commands_path),
            )
        )

    rosbag = Path(bundle.rosbag) if bundle.rosbag else None
    if rosbag and rosbag.exists():
        try:
            stdout, error = _bag_info(str(ros_config["ros2_bin"]), rosbag, int(ros_config["bag_info_timeout_seconds"]))
        except subprocess.TimeoutExpired:
            stdout, error = "", "ros2 bag info timed out"
        if stdout:
            snapshots.append(
                RosSnapshot(
                    snapshot_id=f"ros_{len(snapshots) + 1:05d}",
                    source="rosbag_info",
                    topics=_unique_matches(TOPIC_PATTERN, stdout),
                    summary=stdout[:1200],
                    evidence_path=str(rosbag),
                )
            )
        if error:
            notes.append(error)
    elif rosbag:
        notes.append(f"rosbag not found: {rosbag}")

    rviz_config = _parse_rviz_config(Path(bundle.rviz_config) if bundle.rviz_config else None)
    rviz_topics = [item for item in rviz_config.get("topics", []) if isinstance(item, str)]
    if rviz_topics or rviz_config.get("fixed_frame"):
        snapshots.append(
            RosSnapshot(
                snapshot_id=f"ros_{len(snapshots) + 1:05d}",
                source="rviz_config",
                topics=rviz_topics,
                frames=[str(rviz_config["fixed_frame"])] if rviz_config.get("fixed_frame") else [],
                summary="RViz config parsed for displays, fixed frame, and topics.",
                evidence_path=str(rviz_config.get("path", context.run_paths.rviz_state_path)),
            )
        )

    gazebo_state = _parse_gazebo_log(Path(bundle.gazebo_log) if bundle.gazebo_log else None)

    write_jsonl(context.run_paths.ros_snapshots_path, [snapshot.to_dict() for snapshot in snapshots])
    write_json(context.run_paths.rviz_state_path, rviz_config)
    write_json(context.run_paths.gazebo_state_path, gazebo_state)
    record_artifact(context.database_path, manifest.run_id, "ros_snapshots", context.run_paths.ros_snapshots_path)
    record_artifact(context.database_path, manifest.run_id, "rviz_state", context.run_paths.rviz_state_path)
    record_artifact(context.database_path, manifest.run_id, "gazebo_state", context.run_paths.gazebo_state_path)
    return {
        "snapshot_count": len(snapshots),
        "rviz_config_present": bool(rviz_config.get("exists")),
        "gazebo_log_present": bool(gazebo_state.get("exists")),
        "notes": notes,
    }
