from __future__ import annotations

from collections import defaultdict

from screen_instructor.artifacts import load_frames, load_manifest, load_ocr_blocks
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import FrameLabel
from screen_instructor.storage import record_artifact

from .common import StageContext


CATEGORY_KEYWORDS = {
    "terminal": ("ros2", "colcon", "cmake", "error", "warning", "launch", "build", "$", "bash"),
    "rviz": ("rviz", "displays", "marker", "fixed frame", "global options", "laser", "map"),
    "gazebo": ("gazebo", "simulation", "world", "physics", "model", "joint", "spawn"),
    "browser_docs": ("http", "readme", "documentation", "docs", "tutorial"),
    "face_camera": ("camera", "webcam", "microphone", "recording"),
    "code_editor": (
        "#include",
        "def ",
        "class ",
        "return",
        "int ",
        "float ",
        "void ",
        "std::",
        "->",
        "package.xml",
        "setup.py",
        ".urdf",
        "urdf >",
        "robot >",
        "xacro",
        "rgba=",
        "radius=",
        "length=",
        "effort=",
        "velocity=",
        "<robot",
        "<link",
        "<joint",
        "<origin",
        "<inertial",
        "<visual",
        "<collision",
        "<geometry",
        "<cylinder",
        "<box",
        "<material",
        "<limit",
    ),
}


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    frames = load_frames(context.run_paths.frame_manifest_path)
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    per_frame_text: dict[str, list[str]] = defaultdict(list)
    per_frame_evidence: dict[str, list[str]] = defaultdict(list)
    for block in ocr_blocks:
        if block.text:
            per_frame_text[block.frame_id].append(block.text.lower())
            per_frame_evidence[block.frame_id].append(f"{block.region_type}:{block.text[:80]}")

    labels: list[FrameLabel] = []
    for frame in frames:
        joined = "\n".join(per_frame_text.get(frame.frame_id, []))
        scores = {category: 0 for category in CATEGORY_KEYWORDS}
        for category, keywords in CATEGORY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in joined:
                    scores[category] += 1

        if scores["rviz"] > 0 and scores["code_editor"] == 0:
            screen_type = "rviz"
            subtype = "robotics_visualization"
        elif scores["code_editor"] > 0:
            screen_type = "code_editor"
            subtype = "urdf_or_code_edit" if any(token in joined for token in ("urdf", "<robot", "<link", "<joint")) else "source_edit"
        elif scores["terminal"] >= 2 and scores["code_editor"] == 0:
            screen_type = "terminal"
            subtype = "build_or_ros_command" if any(token in joined for token in ("colcon", "ros2", "cmake")) else "terminal_output"
        elif scores["browser_docs"] > 0:
            screen_type = "browser_docs"
            subtype = "documentation"
        elif scores["gazebo"] > 0:
            screen_type = "gazebo"
            subtype = "simulation"
        elif scores["face_camera"] > 0:
            screen_type = "face_camera"
            subtype = "camera_intro"
        else:
            screen_type = "unknown"
            subtype = "no_reliable_visible_text"

        total_hits = sum(scores.values())
        confidence = min(0.95, 0.25 + 0.12 * total_hits) if total_hits else 0.25
        labels.append(
            FrameLabel(
                frame_id=frame.frame_id,
                timestamp=frame.timestamp,
                screen_type=screen_type,
                confidence=confidence,
                evidence=per_frame_evidence.get(frame.frame_id, ["no_ocr_evidence"]),
                screen_category=screen_type,
                screen_subtype=subtype,
            )
        )

    write_jsonl(context.run_paths.labels_path, [label.to_dict() for label in labels])
    record_artifact(context.database_path, manifest.run_id, "labels", context.run_paths.labels_path)
    unknown_count = sum(1 for label in labels if label.screen_type == "unknown")
    return {"label_count": len(labels), "unknown_label_count": unknown_count}
