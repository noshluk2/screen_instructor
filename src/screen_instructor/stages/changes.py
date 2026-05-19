from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from screen_instructor.artifacts import load_frames, load_labels, load_manifest, load_ocr_blocks
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import ChangeRecord
from screen_instructor.storage import record_artifact

from .common import StageContext, sha256_file


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    frames = sorted(load_frames(context.run_paths.frame_manifest_path), key=lambda item: item.timestamp)
    labels = {label.frame_id: label for label in load_labels(context.run_paths.labels_path)}
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    text_by_frame: dict[str, str] = defaultdict(str)
    for block in ocr_blocks:
        if block.text:
            text_by_frame[block.frame_id] += f"\n[{block.region_type}] {block.text}"

    changes: list[ChangeRecord] = []
    for index in range(len(frames) - 1):
        previous = frames[index]
        current = frames[index + 1]
        previous_label = labels.get(previous.frame_id)
        current_label = labels.get(current.frame_id)
        previous_hash = sha256_file(path_from(previous.path))
        current_hash = sha256_file(path_from(current.path))
        previous_text = text_by_frame.get(previous.frame_id, "")
        current_text = text_by_frame.get(current.frame_id, "")
        text_similarity = SequenceMatcher(None, previous_text, current_text).ratio()

        if previous_hash == current_hash and text_similarity > 0.98 and previous_label == current_label:
            continue

        if previous_label and current_label and previous_label.screen_type != current_label.screen_type:
            change_type = "screen_type_switch"
            summary = f"screen changed from {previous_label.screen_type} to {current_label.screen_type}"
            confidence = 0.85
        elif current_label and current_label.screen_type == "terminal" and text_similarity < 0.9:
            change_type = "terminal_output_update"
            summary = f"terminal content changed ({int((1 - text_similarity) * 100)}% diff)"
            confidence = 0.8
        elif current_label and current_label.screen_type == "code_editor" and text_similarity < 0.9:
            change_type = "code_edit"
            summary = f"editor content changed ({int((1 - text_similarity) * 100)}% diff)"
            confidence = 0.82
        elif current_label and current_label.screen_type in {"rviz", "gazebo"}:
            change_type = "visualization_update"
            summary = f"{current_label.screen_type} frame changed"
            confidence = 0.72
        else:
            change_type = "frame_update"
            summary = "sampled frame changed"
            confidence = 0.6

        changes.append(
            ChangeRecord(
                change_id=f"chg_{len(changes) + 1:05d}",
                from_frame=previous.frame_id,
                to_frame=current.frame_id,
                timestamp_start=previous.timestamp,
                timestamp_end=current.timestamp,
                change_type=change_type,
                summary=summary,
                confidence=confidence,
            )
        )

    write_jsonl(context.run_paths.changes_path, [change.to_dict() for change in changes])
    record_artifact(context.database_path, manifest.run_id, "changes", context.run_paths.changes_path)
    return {"change_count": len(changes)}


def path_from(raw_path: str) -> Path:
    return Path(raw_path)
