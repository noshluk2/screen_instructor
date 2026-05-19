from __future__ import annotations

from pathlib import Path

from screen_instructor.artifacts import load_manifest, load_segments
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import FrameSample
from screen_instructor.storage import record_artifact

from .common import StageContext, distribute_timestamps, extract_frame, sha256_file


def _segment_interval(segment_type: str, sampling: dict[str, float]) -> float:
    if segment_type in {"code_edit", "dense_change"}:
        return float(sampling["dense_interval_seconds"])
    if segment_type in {"rviz_motion", "gazebo_motion", "burst"}:
        return float(sampling["burst_interval_seconds"])
    return float(sampling["sparse_interval_seconds"])


def _sampling_timestamps(start: float, end: float, interval: float, max_frames: int) -> list[tuple[float, str]]:
    base = distribute_timestamps(start=start, end=end, interval=interval, max_frames=max_frames)
    duration = max(0.0, end - start)
    anchors = [
        (round(start, 3), "segment_start"),
        (round(start + duration / 2.0, 3), "segment_midpoint"),
        (round(max(start, end - 0.05), 3), "segment_end"),
    ]
    reason_by_timestamp = {timestamp: "interval" for timestamp in base}
    for timestamp, reason in anchors:
        if len(reason_by_timestamp) < max_frames or timestamp in reason_by_timestamp:
            reason_by_timestamp[timestamp] = reason if timestamp not in reason_by_timestamp else reason_by_timestamp[timestamp] + f"+{reason}"
    return [(timestamp, reason_by_timestamp[timestamp]) for timestamp in sorted(reason_by_timestamp)]


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    segments = load_segments(context.run_paths.segments_path)
    sampling = context.config["sampling"]
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    video_path = Path(manifest.source_video_path)

    frames: list[FrameSample] = []
    seen_hashes: dict[str, str] = {}
    duplicate_count = 0
    segment_sample_counts: dict[str, int] = {}
    index = 1
    for segment in segments:
        interval = _segment_interval(segment.segment_type, sampling)
        max_frames = int(sampling["max_frames_per_segment"])
        timestamp_reasons = _sampling_timestamps(
            start=segment.t_start,
            end=segment.t_end,
            interval=interval,
            max_frames=max_frames,
        )
        segment_sample_counts[segment.segment_id] = len(timestamp_reasons)
        for timestamp, anchor_reason in timestamp_reasons:
            frame_id = f"frame_{index:05d}"
            output_path = context.run_paths.frames_dir / f"{frame_id}.png"
            extract_frame(video_path, timestamp, output_path, ffmpeg_bin)
            content_hash = sha256_file(output_path)
            duplicate_of = seen_hashes.get(content_hash)
            if duplicate_of is None:
                seen_hashes[content_hash] = frame_id
            else:
                duplicate_count += 1
            frames.append(
                FrameSample(
                    frame_id=frame_id,
                    timestamp=timestamp,
                    path=str(output_path),
                    segment_id=segment.segment_id,
                    screen_type_hint=segment.segment_type,
                    content_hash=content_hash,
                    duplicate_of=duplicate_of,
                    is_duplicate=duplicate_of is not None,
                    sample_reason=f"{segment.segment_type}:{segment.reason}:{anchor_reason}:interval={interval}:budget={max_frames}",
                )
            )
            index += 1

    write_jsonl(context.run_paths.frame_manifest_path, [frame.to_dict() for frame in frames])
    record_artifact(context.database_path, manifest.run_id, "frame_manifest", context.run_paths.frame_manifest_path)
    return {
        "frame_count": len(frames),
        "duplicate_frame_count": duplicate_count,
        "unique_frame_count": len(frames) - duplicate_count,
        "segment_sample_counts": segment_sample_counts,
        "anchor_sampling_enabled": True,
    }
