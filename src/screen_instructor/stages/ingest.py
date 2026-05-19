from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from screen_instructor.jsonio import write_json
from screen_instructor.runtime import CommandError, run_command
from screen_instructor.schemas import Manifest
from screen_instructor.storage import record_artifact, record_run
from screen_instructor.utils import now_utc_iso, safe_slug

from .common import StageContext, parse_fps, probe_video


def _video_fingerprint(video_path: Path, metadata: dict[str, Any], fps: float, width: int, height: int) -> str:
    stat = video_path.stat()
    payload = {
        "path": str(video_path.resolve()),
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "duration": metadata.get("format", {}).get("duration"),
        "fps": round(fps, 6),
        "width": width,
        "height": height,
        "streams": [
            {
                "codec_type": stream.get("codec_type"),
                "codec_name": stream.get("codec_name"),
                "width": stream.get("width"),
                "height": stream.get("height"),
                "avg_frame_rate": stream.get("avg_frame_rate"),
                "sample_rate": stream.get("sample_rate"),
                "channels": stream.get("channels"),
            }
            for stream in metadata.get("streams", [])
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _input_preflight(
    context: StageContext,
    video_path: Path,
    metadata: dict[str, Any],
    video_stream: dict[str, Any],
    audio_stream: dict[str, Any] | None,
    duration: float,
    fps: float,
    width: int,
    height: int,
    frame_count: int,
) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = []
    stat = video_path.stat()
    suffix = video_path.suffix.lower()

    if stat.st_size <= 0:
        failures.append("Input video is empty.")
    if duration <= 0:
        failures.append("Input video duration could not be detected.")
    if fps <= 0:
        failures.append("Input video FPS could not be detected.")
    if width <= 0 or height <= 0:
        failures.append("Input video dimensions could not be detected.")
    if frame_count <= 0:
        warnings.append("Frame count could not be detected; downstream stages will estimate from duration and FPS.")
    if audio_stream is None:
        warnings.append("Input video has no audio stream; generated narration will be required for a voiced lecture.")
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
        warnings.append(f"Input extension {suffix or '<none>'} is not one of the common tested video extensions.")

    disk_usage = shutil.disk_usage(context.run_paths.run_dir)
    estimated_workspace_bytes = int(max(stat.st_size * 1.5, width * height * 4 * max(1, min(frame_count, 200)) * 0.03))
    if disk_usage.free < estimated_workspace_bytes:
        warnings.append(
            "Available disk space may be low for frame extraction and rendering "
            f"({disk_usage.free} bytes free, estimated {estimated_workspace_bytes} bytes needed)."
        )

    codec_name = video_stream.get("codec_name")
    if codec_name not in {"h264", "hevc", "mpeg4", "vp8", "vp9", "av1", None}:
        warnings.append(f"Video codec {codec_name} is less commonly tested; ffmpeg fallback may re-encode during assembly.")

    return {
        "status": "failed" if failures else "passed",
        "failures": failures,
        "warnings": warnings,
        "checks": {
            "input_exists": video_path.exists(),
            "size_bytes": stat.st_size,
            "extension": suffix,
            "duration_sec": duration,
            "fps": fps,
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "has_audio": audio_stream is not None,
            "video_codec": codec_name,
            "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
            "free_disk_bytes": disk_usage.free,
            "estimated_workspace_bytes": estimated_workspace_bytes,
            "stream_count": len(metadata.get("streams", [])),
        },
    }


def _extract_source_audio(context: StageContext, video_path: Path, audio_stream: dict[str, Any] | None) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "status": "missing" if audio_stream is None else "pending",
        "source_video_path": str(video_path.resolve()),
        "source_audio_path": str(context.run_paths.source_audio_path),
        "codec_name": audio_stream.get("codec_name") if audio_stream else None,
        "sample_rate": int(audio_stream["sample_rate"]) if audio_stream and str(audio_stream.get("sample_rate", "")).isdigit() else None,
        "channels": int(audio_stream["channels"]) if audio_stream and str(audio_stream.get("channels", "")).isdigit() else None,
        "duration_sec": None,
        "loudness_proxy": None,
        "silence_ratio": None,
        "notes": [],
    }
    if audio_stream is None:
        manifest["notes"].append("Source video has no audio stream.")
        write_json(context.run_paths.source_audio_manifest_path, manifest)
        return manifest

    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    context.run_paths.source_audio_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "24000",
        str(context.run_paths.source_audio_path),
    ]
    try:
        run_command(command)
        manifest["status"] = "extracted"
        if context.run_paths.source_audio_path.exists():
            manifest["size_bytes"] = context.run_paths.source_audio_path.stat().st_size
    except CommandError as exc:
        manifest["status"] = "failed"
        manifest["notes"].append(str(exc))
    write_json(context.run_paths.source_audio_manifest_path, manifest)
    return manifest


def run(context: StageContext, video_path: Path) -> dict[str, object]:
    ffprobe_bin = context.config["pipeline"]["ffprobe_bin"]
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    metadata = probe_video(video_path, ffprobe_bin)
    streams = metadata.get("streams", [])
    video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    if video_stream is None:
        raise ValueError(f"No video stream detected in {video_path}")

    duration = float(metadata.get("format", {}).get("duration", 0.0))
    fps = parse_fps(video_stream.get("avg_frame_rate"))
    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))
    frame_count = int(video_stream.get("nb_frames") or round(duration * fps))
    fingerprint = _video_fingerprint(video_path, metadata, fps, width, height)
    preflight = _input_preflight(
        context,
        video_path,
        metadata,
        video_stream,
        audio_stream,
        duration,
        fps,
        width,
        height,
        frame_count,
    )
    if preflight["status"] == "failed":
        write_json(context.run_paths.media_manifest_path, {"run_id": context.run_paths.run_id, "status": "failed", "preflight": preflight})
        raise ValueError("Input preflight failed: " + "; ".join(preflight["failures"]))

    media_manifest = {
        "run_id": context.run_paths.run_id,
        "status": "ready",
        "source_video_path": str(video_path.resolve()),
        "normalized_video_path": str(video_path.resolve()),
        "normalization_strategy": "reference_source_video",
        "video_fingerprint": fingerprint,
        "duration_sec": duration,
        "fps": fps,
        "width": width,
        "height": height,
        "frame_count": frame_count,
        "has_audio": audio_stream is not None,
        "transcoded": False,
        "preflight": preflight,
        "notes": ["No video transcode needed for V1; downstream stages read the source video directly."],
    }
    write_json(context.run_paths.media_manifest_path, media_manifest)
    audio_manifest = _extract_source_audio(context, video_path, audio_stream)

    notes = []
    if audio_stream:
        notes.append("Source audio extracted for assembly fallback and future speech-aware segmentation.")
    else:
        notes.append("Silent source video: pipeline will render video-only unless generated narration is available.")
    manifest = Manifest(
        run_id=context.run_paths.run_id,
        video_id=safe_slug(video_path.stem),
        source_video_path=str(video_path.resolve()),
        fps=fps,
        width=width,
        height=height,
        duration_sec=duration,
        frame_count=frame_count,
        has_audio=audio_stream is not None,
        created_at=now_utc_iso(),
        notes=notes,
        video_fingerprint=fingerprint,
        media_manifest_path=str(context.run_paths.media_manifest_path),
        source_audio_manifest_path=str(context.run_paths.source_audio_manifest_path),
    )
    write_json(context.run_paths.manifest_path, manifest.to_dict())
    record_run(context.database_path, manifest, status="ingested")
    for kind, artifact in (
        ("manifest", context.run_paths.manifest_path),
        ("media_manifest", context.run_paths.media_manifest_path),
        ("source_audio_manifest", context.run_paths.source_audio_manifest_path),
    ):
        record_artifact(context.database_path, manifest.run_id, kind, artifact)
    if audio_manifest.get("status") == "extracted":
        record_artifact(context.database_path, manifest.run_id, "source_audio", context.run_paths.source_audio_path)
    return {
        "run_id": manifest.run_id,
        "duration_sec": manifest.duration_sec,
        "fps": manifest.fps,
        "frame_count": manifest.frame_count,
        "has_audio": manifest.has_audio,
        "video_fingerprint": fingerprint,
        "preflight_status": preflight["status"],
        "preflight_warning_count": len(preflight["warnings"]),
    }
