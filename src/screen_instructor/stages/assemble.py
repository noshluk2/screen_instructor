from __future__ import annotations

from pathlib import Path
from typing import Any

from screen_instructor.artifacts import load_concept_requests, load_lecture_edit_plan, load_manifest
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


def _resolve_run_path(context: StageContext, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else context.run_paths.run_dir / path


def _srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, remainder = divmod(millis, 3600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _read_text(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace").strip()


def _write_output_subtitles(context: StageContext, blocks: list[Any]) -> None:
    lines: list[str] = []
    cursor = 0.0
    for index, block in enumerate(blocks, start=1):
        text = _read_text(_resolve_run_path(context, block.narration_text_path))
        duration = float(block.output_duration_sec or 0.0)
        if text and duration > 0:
            lines.extend([str(index), f"{_srt_time(cursor)} --> {_srt_time(cursor + duration)}", text, ""])
        cursor += max(0.0, duration)
    context.run_paths.subtitles_path.write_text("\n".join(lines), encoding="utf-8")


def _missing_block_audio(context: StageContext, blocks: list[Any]) -> list[str]:
    missing: list[str] = []
    for block in blocks:
        audio_path = _resolve_run_path(context, block.narration_audio_path)
        if not audio_path or not _available_file(audio_path):
            missing.append(block.block_id)
    return missing


def _block_visual_path(context: StageContext, block: Any) -> Path | None:
    visual_path = _resolve_run_path(context, block.visual_asset_path)
    if visual_path and _available_file(visual_path):
        return visual_path
    hold_frame_path = _resolve_run_path(context, block.hold_frame_path)
    if hold_frame_path and _available_file(hold_frame_path):
        return hold_frame_path
    return None


def _build_timing_qa(
    context: StageContext,
    blocks: list[Any],
    final_duration_sec: float | None = None,
    status_override: str | None = None,
) -> dict[str, Any]:
    concept_requests = load_concept_requests(context.run_paths.concept_requests_path) if context.run_paths.concept_requests_path.exists() else []
    requested = {request.concept_key for request in concept_requests}
    covered = {concept_id for block in blocks for concept_id in block.concept_ids}
    missing_concepts = sorted(requested - covered)
    missing_audio = _missing_block_audio(context, blocks)
    missing_visuals = [
        block.block_id
        for block in blocks
        if block.block_type == "concept_insert" and not _block_visual_path(context, block)
    ]
    invalid_duration_blocks = [block.block_id for block in blocks if float(block.output_duration_sec or 0.0) <= 0]
    expected_duration = round(sum(float(block.output_duration_sec or 0.0) for block in blocks), 3)
    duration_delta = round(abs((final_duration_sec or 0.0) - expected_duration), 3) if final_duration_sec is not None else None
    failures: list[str] = []
    warnings: list[str] = []
    if missing_concepts:
        failures.append("One or more concept requests are absent from the edit plan.")
    if missing_visuals:
        failures.append("One or more concept insert blocks are missing a visual asset or hold-frame fallback.")
    if invalid_duration_blocks:
        failures.append("One or more edit blocks have invalid durations.")
    if missing_audio:
        warnings.append("One or more edit blocks are missing narration audio.")
    if duration_delta is not None and duration_delta > 0.75:
        failures.append("Rendered duration differs from the edit-plan duration by more than 0.75 seconds.")
    status = status_override or ("failed" if failures else "partial" if warnings else "passed")
    report = {
        "status": status,
        "edit_plan_block_count": len(blocks),
        "expected_output_duration_sec": expected_duration,
        "final_output_duration_sec": round(final_duration_sec, 3) if final_duration_sec is not None else None,
        "duration_delta_sec": duration_delta,
        "concept_request_count": len(concept_requests),
        "covered_concepts": sorted(covered),
        "missing_concepts": missing_concepts,
        "missing_audio_blocks": missing_audio,
        "missing_visual_blocks": missing_visuals,
        "invalid_duration_blocks": invalid_duration_blocks,
        "generic_visual_blocks": [block.block_id for block in blocks if getattr(block, "visual_is_generic", False)],
        "failures": failures,
        "warnings": warnings,
    }
    write_json(context.run_paths.timing_qa_path, report)
    return report


def _concat_list_line(path: Path) -> str:
    escaped = str(path).replace("'", "'\\''")
    return f"file '{escaped}'"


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


def _render_walkthrough_block(
    context: StageContext,
    source_video: Path,
    block: Any,
    output_path: Path,
) -> dict[str, Any]:
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    ffprobe_bin = context.config["pipeline"]["ffprobe_bin"]
    audio_path = _resolve_run_path(context, block.narration_audio_path)
    if not audio_path or not _available_file(audio_path):
        raise FileNotFoundError(f"Missing narration audio for {block.block_id}: {block.narration_audio_path}")
    source_start = max(0.0, float(block.source_start or 0.0))
    source_end = max(source_start + 0.05, float(block.source_end or source_start + 0.05))
    source_duration = round(source_end - source_start, 3)
    audio_duration = _media_duration(ffprobe_bin, audio_path)
    output_duration = round(max(source_duration, audio_duration), 3)
    video_padding = round(max(0.0, output_duration - source_duration), 3)
    audio_padding = round(max(0.0, output_duration - audio_duration), 3)
    video_filter = f"[0:v]trim=start={source_start:.3f}:end={source_end:.3f},setpts=PTS-STARTPTS"
    if video_padding > 0.01:
        video_filter += f",tpad=stop_mode=clone:stop_duration={video_padding:.3f}"
    video_filter += ",format=yuv420p[v]"
    audio_filter = "[1:a]asetpts=PTS-STARTPTS"
    if audio_padding > 0.01:
        audio_filter += f",apad=pad_dur={audio_padding:.3f}"
    audio_filter += "[a]"
    command = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(source_video),
        "-i",
        str(audio_path),
        "-filter_complex",
        f"{video_filter};{audio_filter}",
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{output_duration:.3f}",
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
        str(output_path),
    ]
    run_command(command)
    return {
        "block_id": block.block_id,
        "block_type": block.block_type,
        "output_path": str(output_path),
        "source_duration_sec": source_duration,
        "audio_duration_sec": round(audio_duration, 3),
        "output_duration_sec": output_duration,
        "video_padding_sec": video_padding,
        "audio_padding_sec": audio_padding,
    }


def _render_image_block(
    context: StageContext,
    block: Any,
    output_path: Path,
    width: int,
    height: int,
) -> dict[str, Any]:
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    ffprobe_bin = context.config["pipeline"]["ffprobe_bin"]
    image_path = _block_visual_path(context, block)
    audio_path = _resolve_run_path(context, block.narration_audio_path)
    if not image_path:
        raise FileNotFoundError(f"Missing visual or hold frame for {block.block_id}")
    if not audio_path or not _available_file(audio_path):
        raise FileNotFoundError(f"Missing narration audio for {block.block_id}: {block.narration_audio_path}")
    audio_duration = _media_duration(ffprobe_bin, audio_path)
    output_duration = round(max(float(block.output_duration_sec or 0.0), audio_duration, 0.05), 3)
    scale_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=white,format=yuv420p"
    )
    command = [
        ffmpeg_bin,
        "-y",
        "-loop",
        "1",
        "-i",
        str(image_path),
        "-i",
        str(audio_path),
        "-t",
        f"{output_duration:.3f}",
        "-vf",
        scale_filter,
        "-map",
        "0:v:0",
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
        str(output_path),
    ]
    run_command(command)
    return {
        "block_id": block.block_id,
        "block_type": block.block_type,
        "output_path": str(output_path),
        "visual_path": str(image_path),
        "audio_duration_sec": round(audio_duration, 3),
        "output_duration_sec": output_duration,
    }


def _assemble_from_edit_plan(context: StageContext, source_video: Path, blocks: list[Any]) -> dict[str, Any]:
    manifest = load_manifest(context.run_paths.manifest_path)
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    ffprobe_bin = context.config["pipeline"]["ffprobe_bin"]
    render_blocks_dir = context.run_paths.render_dir / "blocks"
    render_blocks_dir.mkdir(parents=True, exist_ok=True)
    rendered_blocks: list[dict[str, Any]] = []
    for index, block in enumerate(blocks, start=1):
        output_path = render_blocks_dir / f"{index:05d}_{block.block_id}.mp4"
        if block.block_type == "walkthrough":
            rendered_blocks.append(_render_walkthrough_block(context, source_video, block, output_path))
        else:
            rendered_blocks.append(_render_image_block(context, block, output_path, manifest.width, manifest.height))

    concat_path = context.run_paths.render_dir / "edit_plan_concat.txt"
    concat_path.write_text("\n".join(_concat_list_line(Path(item["output_path"])) for item in rendered_blocks) + "\n", encoding="utf-8")
    final_lecture = context.run_paths.final_lecture_path
    command = [
        ffmpeg_bin,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_path),
        "-c",
        "copy",
        str(final_lecture),
    ]
    run_command(command)
    final_duration = _media_duration(ffprobe_bin, final_lecture)
    _write_output_subtitles(context, blocks)
    timing_qa = _build_timing_qa(context, blocks, final_duration_sec=final_duration)
    final_exists = _available_file(final_lecture)
    render_manifest = {
        "run_id": manifest.run_id,
        "status": "rendered" if final_exists else "failed",
        "source_video_path": str(source_video),
        "source_video_has_audio": manifest.has_audio,
        "audio_strategy": "edit_plan_generated_blocks",
        "assembly_strategy": "edit_plan_generated_blocks",
        "edit_plan_path": str(context.run_paths.lecture_edit_plan_path),
        "edit_plan_block_count": len(blocks),
        "rendered_blocks": rendered_blocks,
        "expected_output_duration_sec": timing_qa["expected_output_duration_sec"],
        "final_output_duration_sec": timing_qa["final_output_duration_sec"],
        "timing_qa_path": str(context.run_paths.timing_qa_path),
        "final_lecture_path": str(final_lecture),
        "final_lecture_exists": final_exists,
        "final_lecture_size_bytes": final_lecture.stat().st_size if final_exists else 0,
        "render_command": command,
        "notes": ["Rendered from timeline/lecture_edit_plan.json using per-block narration audio."],
    }
    write_json(context.run_paths.render_manifest_path, render_manifest)
    record_artifact(context.database_path, manifest.run_id, "timing_qa", context.run_paths.timing_qa_path)
    record_artifact(context.database_path, manifest.run_id, "render_manifest", context.run_paths.render_manifest_path)
    if final_exists:
        record_artifact(context.database_path, manifest.run_id, "final_lecture", final_lecture)
    return {
        "status": render_manifest["status"],
        "audio_strategy": "edit_plan_generated_blocks",
        "final_lecture_path": str(final_lecture),
        "render_manifest_path": str(context.run_paths.render_manifest_path),
        "timing_qa_path": str(context.run_paths.timing_qa_path),
        "edit_plan_block_count": len(blocks),
        "fallback_used": False,
    }


def _assemble_legacy(context: StageContext, edit_plan_notes: list[str] | None = None) -> dict[str, Any]:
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
        "notes": [*(edit_plan_notes or []), *notes],
    }
    write_json(context.run_paths.render_manifest_path, render_manifest)
    blocks = load_lecture_edit_plan(context.run_paths.lecture_edit_plan_path) if context.run_paths.lecture_edit_plan_path.exists() else []
    _build_timing_qa(context, blocks, status_override="partial" if blocks else "not_applicable")
    record_artifact(context.database_path, manifest.run_id, "timing_qa", context.run_paths.timing_qa_path)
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


def _assemble(context: StageContext) -> dict[str, Any]:
    manifest = load_manifest(context.run_paths.manifest_path)
    source_video = Path(manifest.source_video_path)
    if not source_video.exists():
        raise FileNotFoundError(f"Source video not found: {source_video}")
    if context.run_paths.lecture_edit_plan_path.exists():
        blocks = load_lecture_edit_plan(context.run_paths.lecture_edit_plan_path)
        if blocks:
            missing_audio = _missing_block_audio(context, blocks)
            _build_timing_qa(context, blocks, status_override="partial" if missing_audio else None)
            if not missing_audio:
                return _assemble_from_edit_plan(context, source_video, blocks)
            if context.source_inputs.generate_voice:
                raise RuntimeError("Edit-plan assembly requires block narration audio, but these blocks are missing: " + ", ".join(missing_audio))
            return _assemble_legacy(
                context,
                [
                    "Edit plan exists, but block narration audio is incomplete; using legacy assembly until --generate-voice produces audio/blocks/*.wav.",
                    f"Missing block audio: {', '.join(missing_audio)}",
                ],
            )
    return _assemble_legacy(context)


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
