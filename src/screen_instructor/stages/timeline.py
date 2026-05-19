from __future__ import annotations

from screen_instructor.artifacts import (
    load_code_snapshots,
    load_events,
    load_manifest,
    load_ocr_blocks,
    load_ros_snapshots,
    load_terminal_commands,
)
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import LectureTimelineEvent
from screen_instructor.storage import record_artifact

from .common import StageContext


def _active_app(screen_type: str) -> str:
    mapping = {
        "terminal": "Terminal",
        "code_editor": "Code Editor",
        "rviz": "RViz2",
        "gazebo": "Gazebo",
        "browser_docs": "Browser/Docs",
    }
    return mapping.get(screen_type, "Desktop")


def _teaching_intent(event_type: str, title: str) -> str:
    mapping = {
        "build_command": "Explain how building validates the ROS2 workspace and reveals dependency or compile issues.",
        "launch_rviz": "Explain how RViz visualizes ROS2 topic and frame data.",
        "launch_gazebo": "Explain how Gazebo is used to test simulation behavior.",
        "path_visible_in_rviz": "Connect the visualized path to the planner or sensor pipeline being taught.",
        "gazebo_simulation": "Explain what the simulation result proves about the robot behavior.",
        "robot_motion_detected": "Explain how observed robot motion validates the code or launch setup.",
        "implement_heuristic": "Explain the algorithmic idea behind the heuristic and why it matters.",
        "algorithm_implementation": "Explain the code change and connect it to the tutorial objective.",
        "build_error": "Explain the error and how to reason about fixing it.",
        "edit_urdf_model": "Explain how the URDF file describes robot links, joints, visuals, collisions, inertial properties, and motion limits.",
    }
    return mapping.get(event_type, f"Explain why this step matters: {title}.")


def _matching_terminal_context(event_type: str, commands: list[dict[str, object]]) -> list[dict[str, object]]:
    if event_type in {"build_command", "build_error"}:
        categories = {"build", "error"}
    elif event_type in {"launch_rviz", "path_visible_in_rviz", "rviz_update"}:
        categories = {"rviz", "launch", "topic"}
    elif event_type in {"launch_gazebo", "gazebo_simulation", "robot_motion_detected"}:
        categories = {"gazebo", "launch", "service"}
    else:
        categories = {"terminal", "run_node", "topic", "service", "action"}
    return [command for command in commands if command.get("category") in categories][:3]


def _matching_code_context(event_type: str, code: list[dict[str, object]]) -> list[dict[str, object]]:
    if event_type in {"algorithm_implementation", "implement_heuristic", "update_open_set", "code_edit"}:
        preferred = {"source_code", "ros_launch_file", "ros_package_manifest", "cmake_build_file"}
        return [
            {
                "relative_path": item["relative_path"],
                "role": item["role"],
                "excerpt": str(item["excerpt"])[:600],
            }
            for item in code
            if item.get("role") in preferred
        ][:3]
    return []


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    events = load_events(context.run_paths.events_path)
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    terminal_commands = [command.to_dict() for command in load_terminal_commands(context.run_paths.terminal_commands_path)]
    code_snapshots = [snapshot.to_dict() for snapshot in load_code_snapshots(context.run_paths.code_snapshot_path)]
    ros_snapshots = load_ros_snapshots(context.run_paths.ros_snapshots_path)

    ocr_by_frame: dict[str, list[str]] = {}
    for block in ocr_blocks:
        if block.text:
            ocr_by_frame.setdefault(block.frame_id, []).append(block.text[:200])

    ros_context = {
        "nodes": sorted({node for snapshot in ros_snapshots for node in snapshot.nodes}),
        "topics": sorted({topic for snapshot in ros_snapshots for topic in snapshot.topics}),
        "services": sorted({service for snapshot in ros_snapshots for service in snapshot.services}),
        "actions": sorted({action for snapshot in ros_snapshots for action in snapshot.actions}),
        "frames": sorted({frame for snapshot in ros_snapshots for frame in snapshot.frames}),
    }

    timeline: list[LectureTimelineEvent] = []
    for index, event in enumerate(events, start=1):
        exact_text = []
        for evidence in event.evidence:
            if evidence and len(exact_text) < 5:
                exact_text.append(evidence[:220])
        terminal_context = _matching_terminal_context(event.event_type, terminal_commands)
        code_context = _matching_code_context(event.event_type, code_snapshots)
        evidence = [
            {"kind": "event", "path": str(context.run_paths.events_path)},
        ]
        if terminal_context:
            evidence.append({"kind": "terminal_log", "path": str(context.run_paths.terminal_commands_path)})
        if code_context:
            evidence.append({"kind": "code_snapshot", "path": str(context.run_paths.code_snapshot_path)})
        if any(ros_context.values()):
            evidence.append({"kind": "ros_snapshot", "path": str(context.run_paths.ros_snapshots_path)})

        timeline.append(
            LectureTimelineEvent(
                event_id=f"tl_{index:05d}",
                start_time=event.t_start,
                end_time=event.t_end,
                event_type=event.event_type,
                active_app=_active_app(event.screen_type),
                title=event.title,
                visual_summary=event.summary,
                ocr_text=exact_text,
                terminal_context=terminal_context,
                code_context=code_context,
                ros_context=ros_context,
                teaching_intent=_teaching_intent(event.event_type, event.title),
                confidence=event.confidence,
                evidence=evidence,
                uncertainties=[] if event.confidence >= 0.7 else ["low confidence visual or OCR inference"],
            )
        )

    write_jsonl(context.run_paths.lecture_timeline_path, [event.to_dict() for event in timeline])
    record_artifact(context.database_path, manifest.run_id, "lecture_timeline", context.run_paths.lecture_timeline_path)
    return {
        "timeline_event_count": len(timeline),
        "ros_topic_count": len(ros_context["topics"]),
        "terminal_context_available": bool(terminal_commands),
        "code_context_available": bool(code_snapshots),
    }
