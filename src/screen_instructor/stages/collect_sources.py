from __future__ import annotations

from pathlib import Path

from screen_instructor.artifacts import load_manifest
from screen_instructor.jsonio import write_json
from screen_instructor.schemas import SourceBundle
from screen_instructor.storage import record_artifact

from .common import StageContext


def _existing_file_or_dir(path: Path | None, label: str, notes: list[str]) -> str | None:
    if path is None:
        return None
    if not path.exists():
        notes.append(f"{label} was provided but does not exist: {path}")
    return str(path)


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    notes: list[str] = []
    source_inputs = context.source_inputs

    bundle = SourceBundle(
        run_id=manifest.run_id,
        workspace_folder=_existing_file_or_dir(source_inputs.workspace_folder, "workspace_folder", notes),
        terminal_log=_existing_file_or_dir(source_inputs.terminal_log, "terminal_log", notes),
        course_outline=_existing_file_or_dir(source_inputs.course_outline, "course_outline", notes),
        rosbag=_existing_file_or_dir(source_inputs.rosbag, "rosbag", notes),
        rviz_config=_existing_file_or_dir(source_inputs.rviz_config, "rviz_config", notes),
        gazebo_log=_existing_file_or_dir(source_inputs.gazebo_log, "gazebo_log", notes),
        voice_ref_audio=_existing_file_or_dir(source_inputs.voice_ref_audio, "voice_ref_audio", notes),
        voice_ref_text=_existing_file_or_dir(source_inputs.voice_ref_text, "voice_ref_text", notes),
        notes=notes,
    )
    write_json(context.run_paths.source_bundle_path, bundle.to_dict())
    record_artifact(context.database_path, manifest.run_id, "source_bundle", context.run_paths.source_bundle_path)
    provided = [
        key
        for key, value in bundle.to_dict().items()
        if key not in {"run_id", "notes"} and value
    ]
    return {
        "provided_source_count": len(provided),
        "notes": notes,
    }
