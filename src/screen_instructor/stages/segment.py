from __future__ import annotations

from importlib.util import find_spec

from screen_instructor.artifacts import load_manifest
from screen_instructor.jsonio import write_json
from screen_instructor.schemas import Segment
from screen_instructor.storage import record_artifact

from .common import StageContext, generate_time_windows


def _split_long_window(start: float, end: float, max_seconds: float) -> list[tuple[float, float]]:
    duration = end - start
    if duration <= max_seconds:
        return [(start, end)]
    windows: list[tuple[float, float]] = []
    cursor = start
    while cursor < end:
        next_cursor = min(end, cursor + max_seconds)
        windows.append((cursor, next_cursor))
        cursor = next_cursor
    return windows


def _detect_scenes(video_path: str) -> list[tuple[float, float]]:
    if find_spec("scenedetect") is None:
        return []
    from scenedetect import SceneManager, open_video  # type: ignore
    from scenedetect.detectors import ContentDetector  # type: ignore

    video = open_video(video_path)
    manager = SceneManager()
    manager.add_detector(ContentDetector())
    manager.detect_scenes(video=video)
    scenes = manager.get_scene_list()
    windows: list[tuple[float, float]] = []
    for start, end in scenes:
        windows.append((_seconds(start), _seconds(end)))
    return windows


def _seconds(timecode: object) -> float:
    seconds = getattr(timecode, "seconds", None)
    if seconds is not None:
        return float(seconds)
    return float(timecode.get_seconds())  # type: ignore[attr-defined]


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    sampling_config = context.config["segmentation"]
    windows = _detect_scenes(manifest.source_video_path)
    used_scene_detection = bool(windows)
    if not windows:
        windows = generate_time_windows(manifest.duration_sec, sampling_config["fallback_segment_seconds"])

    segments: list[Segment] = []
    max_seconds = float(sampling_config["max_segment_seconds"])
    min_seconds = float(sampling_config["min_segment_seconds"])
    index = 1
    for start, end in windows:
        for sub_start, sub_end in _split_long_window(start, end, max_seconds):
            if sub_end - sub_start < min_seconds and segments:
                previous = segments[-1]
                previous.t_end = sub_end
                previous.reason = f"{previous.reason}+merged_short_segment"
                continue
            reason = "scene_change" if used_scene_detection else "fallback_time_window"
            segment_type = "scene_change" if reason == "scene_change" else "time_window"
            segments.append(
                Segment(
                    segment_id=f"seg_{index:04d}",
                    t_start=round(sub_start, 3),
                    t_end=round(sub_end, 3),
                    segment_type=segment_type,
                    reason=reason,
                    confidence=0.85 if reason == "scene_change" else 0.55,
                )
            )
            index += 1

    write_json(context.run_paths.segments_path, [segment.to_dict() for segment in segments])
    record_artifact(context.database_path, manifest.run_id, "segments", context.run_paths.segments_path)
    return {"segment_count": len(segments)}
