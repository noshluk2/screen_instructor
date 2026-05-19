from __future__ import annotations

from pathlib import Path
from typing import Any

from screen_instructor.artifacts import load_manifest
from screen_instructor.components import run_component
from screen_instructor.jsonio import read_json, write_json
from screen_instructor.runtime import CommandError, probe_json, run_command
from screen_instructor.storage import record_artifact

from .common import StageContext


def _available_file(path: Path) -> bool:
    return path.exists() and path.is_file() and path.stat().st_size > 0


def _media_duration(ffprobe_bin: str, path: Path) -> float:
    try:
        payload = probe_json(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-print_format",
                "json",
                str(path),
            ]
        )
        return float(payload.get("format", {}).get("duration", 0.0) or 0.0)
    except Exception:
        return 0.0


def _render_command(
    ffmpeg_bin: str,
    source_video: Path,
    final_lecture: Path,
    audio_strategy: str,
    audio_path: Path | None,
    source_duration: float,
    generated_audio_duration: float,
    reencode_video: bool = False,
) -> tuple[list[str], dict[str, Any]]:
    alignment = {
        "strategy": "none",
        "source_video_duration_sec": round(source_duration, 3),
        "generated_audio_duration_sec": round(generated_audio_duration, 3) if generated_audio_duration else None,
        "video_padding_sec": 0.0,
        "audio_padding_sec": 0.0,
    }
    video_codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"] if reencode_video else ["-c:v", "copy"]
    if audio_strategy == "generated_narration" and audio_path:
        duration_delta = generated_audio_duration - source_duration
        if duration_delta > 0.25:
            padding = round(duration_delta, 3)
            alignment.update({"strategy": "extend_video_to_generated_audio", "video_padding_sec": padding})
            return [
                ffmpeg_bin,
                "-y",
                "-i",
                str(source_video),
                "-i",
                str(audio_path),
                "-filter_complex",
                f"[0:v]tpad=stop_mode=clone:stop_duration={padding}[v]",
                "-map",
                "[v]",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(final_lecture),
            ], alignment
        if duration_delta < -0.25:
            padding = round(abs(duration_delta), 3)
            alignment.update({"strategy": "pad_generated_audio_to_video", "audio_padding_sec": padding})
            return [
                ffmpeg_bin,
                "-y",
                "-i",
                str(source_video),
                "-i",
                str(audio_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                *video_codec,
                "-af",
                f"apad=pad_dur={padding}",
                "-c:a",
                "aac",
                str(final_lecture),
            ], alignment
        alignment["strategy"] = "durations_already_aligned"
        return [
            ffmpeg_bin,
            "-y",
            "-i",
            str(source_video),
            "-i",
            str(audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            *video_codec,
            "-c:a",
            "aac",
            str(final_lecture),
        ], alignment
    if audio_strategy == "source_video_audio":
        return [
            ffmpeg_bin,
            "-y",
            "-i",
            str(source_video),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            *video_codec,
            "-c:a",
            "copy" if not reencode_video else "aac",
            str(final_lecture),
        ], alignment
    return [
        ffmpeg_bin,
        "-y",
        "-i",
        str(source_video),
        "-map",
        "0:v:0",
        "-an",
        *video_codec,
        str(final_lecture),
    ], alignment

def _select_audio_strategy(context: StageContext, source_has_audio: bool) -> tuple[str, Path | None, list[str]]:
    notes: list[str] = []
    generated_audio = context.run_paths.narration_path
    if _available_file(generated_audio):
        return "generated_narration", generated_audio, notes

    if context.run_paths.narration_manifest_path.exists():
        try:
            narration_manifest = read_json(context.run_paths.narration_manifest_path)
        except Exception:
            narration_manifest = {}
        if isinstance(narration_manifest, dict):
            status = narration_manifest.get("status")
            if status != "ready":
                notes.append("Generated narration audio is not available; narration manifest is not ready.")
            elif status == "ready":
                notes.append("Narration manifest is ready, but generated narration WAV has not been rendered yet.")
    else:
        notes.append("Narration manifest is missing, so generated narration cannot be selected.")

    if source_has_audio:
        notes.append("Using original lecture audio because generated narration is unavailable.")
        return "source_video_audio", None, notes

    notes.append("No generated narration or source audio is available; rendering video-only lecture output.")
    return "video_only", None, notes


def _assemble(context: StageContext) -> dict[str, Any]:
    manifest = load_manifest(context.run_paths.manifest_path)
    source_video = Path(manifest.source_video_path)
    if not source_video.exists():
        raise FileNotFoundError(f"Source video not found: {source_video}")

    final_lecture = context.run_paths.final_lecture_path
    final_lecture.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    ffprobe_bin = context.config["pipeline"]["ffprobe_bin"]
    audio_strategy, audio_path, notes = _select_audio_strategy(context, manifest.has_audio)
    source_duration = _media_duration(ffprobe_bin, source_video) or manifest.duration_sec
    generated_audio_duration = _media_duration(ffprobe_bin, audio_path) if audio_strategy == "generated_narration" and audio_path else 0.0

    command, alignment = _render_command(
        ffmpeg_bin,
        source_video,
        final_lecture,
        audio_strategy,
        audio_path,
        source_duration,
        generated_audio_duration,
    )
    fallback_command: list[str] | None = None
    fallback_used = False
    try:
        run_command(command)
    except CommandError:
        fallback_used = True
        fallback_command, fallback_alignment = _render_command(
            ffmpeg_bin,
            source_video,
            final_lecture,
            audio_strategy,
            audio_path,
            source_duration,
            generated_audio_duration,
            reencode_video=True,
        )
        alignment = fallback_alignment
        run_command(fallback_command)

    final_exists = _available_file(final_lecture)
    render_manifest = {
        "run_id": manifest.run_id,
        "status": "rendered" if final_exists else "failed",
        "source_video_path": str(source_video),
        "source_video_has_audio": manifest.has_audio,
        "generated_narration_path": str(context.run_paths.narration_path),
        "generated_narration_exists": _available_file(context.run_paths.narration_path),
        "audio_strategy": audio_strategy,
        "audio_source_path": str(audio_path) if audio_path else str(source_video) if audio_strategy == "source_video_audio" else None,
        "alignment": alignment,
        "final_lecture_path": str(final_lecture),
        "final_lecture_exists": final_exists,
        "final_lecture_size_bytes": final_lecture.stat().st_size if final_exists else 0,
        "render_command": command,
        "fallback_command": fallback_command,
        "fallback_used": fallback_used,
        "notes": notes,
    }
    write_json(context.run_paths.render_manifest_path, render_manifest)
    record_artifact(context.database_path, manifest.run_id, "render_manifest", context.run_paths.render_manifest_path)
    if final_exists:
        record_artifact(context.database_path, manifest.run_id, "final_lecture", final_lecture)
    return {
        "status": render_manifest["status"],
        "audio_strategy": audio_strategy,
        "final_lecture_path": str(final_lecture),
        "render_manifest_path": str(context.run_paths.render_manifest_path),
        "fallback_used": fallback_used,
    }


def run(context: StageContext) -> dict[str, object]:
    return run_component(
        context,
        "18_assembly_export",
        {
            "source_manifest_path": str(context.run_paths.manifest_path),
            "narration_manifest_path": str(context.run_paths.narration_manifest_path),
            "generated_narration_path": str(context.run_paths.narration_path),
            "final_lecture_path": str(context.run_paths.final_lecture_path),
        },
        lambda: _assemble(context),
    )
