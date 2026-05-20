from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

from screen_instructor.artifacts import load_lecture_edit_plan, load_manifest, load_script_chunks
from screen_instructor.components import run_component
from screen_instructor.jsonio import read_json, write_json
from screen_instructor.runtime import CommandError, probe_json, run_command
from screen_instructor.storage import record_artifact

from .common import StageContext


PRONUNCIATION_REPLACEMENTS = {
    "URDF": "U R D F",
    "RViz": "R Viz",
    "RViz2": "R Viz two",
    "ROS2": "ROS two",
    "ROS 2": "ROS two",
    "Gazebo": "Gazebo",
    "xyz": "x y z",
    "rpy": "roll pitch yaw",
}


def _clean_for_voice(text: str) -> str:
    cleaned = text.replace("`", "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    for source, target in PRONUNCIATION_REPLACEMENTS.items():
        cleaned = cleaned.replace(source, target)
    return cleaned.strip()


def _load_sections(transcript_path: Path) -> list[dict[str, str]]:
    if not transcript_path.exists():
        return []
    sections: list[dict[str, str]] = []
    current_heading = "Introduction"
    current: list[str] = []
    for raw_line in transcript_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if current:
                sections.append({"heading": current_heading, "text": _clean_for_voice(" ".join(current))})
            current_heading = line.removeprefix("## ").strip()
            current = []
            continue
        current.append(line)
    if current:
        sections.append({"heading": current_heading, "text": _clean_for_voice(" ".join(current))})
    return [section for section in sections if section["text"]]


def _split_voice_text(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            words = sentence.split()
            for word in words:
                candidate = f"{current} {word}".strip()
                if current and len(candidate) > max_chars:
                    chunks.append(current)
                    current = word
                else:
                    current = candidate
            continue
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def _prepare_split_transcript(sections: list[dict[str, str]], path: Path) -> None:
    lines = ["# Lecture Ready Voice Chunks", ""]
    for section in sections:
        lines.append(f"## {section['heading']}")
        lines.append("")
        lines.append(section["text"])
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _audio_quality(context: StageContext, audio_path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "path": str(audio_path),
        "exists": _available_file(audio_path),
        "warnings": [],
    }
    if not _available_file(audio_path):
        result["warnings"].append("Generated narration file does not exist or is empty.")
        return result
    result["size_bytes"] = audio_path.stat().st_size
    try:
        payload = probe_json(
            [
                context.config["pipeline"]["ffprobe_bin"],
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,sample_rate,channels",
                "-print_format",
                "json",
                str(audio_path),
            ]
        )
        audio_stream = next((stream for stream in payload.get("streams", []) if stream.get("codec_type") == "audio"), {})
        duration = float(payload.get("format", {}).get("duration", 0.0) or 0.0)
        result.update(
            {
                "duration_sec": duration,
                "sample_rate": int(audio_stream["sample_rate"]) if str(audio_stream.get("sample_rate", "")).isdigit() else None,
                "channels": int(audio_stream["channels"]) if str(audio_stream.get("channels", "")).isdigit() else None,
            }
        )
        if duration <= 0:
            result["warnings"].append("Generated narration duration could not be detected.")
        if result.get("sample_rate") != int(context.config["voice"].get("sample_rate", 24000)):
            result["warnings"].append("Generated narration sample rate does not match configured target.")
    except Exception as exc:  # pragma: no cover - diagnostic fallback
        result["warnings"].append(f"Unable to probe generated narration: {exc.__class__.__name__}: {exc}")
    return result


def _resolve_repo_path(context: StageContext, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else context.repo_root / path


def _tail(text: str, limit: int = 4000) -> str:
    return text[-limit:] if len(text) > limit else text


def _available_file(path: Path) -> bool:
    return path.exists() and path.is_file() and path.stat().st_size > 0


def _run_relative(context: StageContext, path: Path) -> str:
    try:
        return str(path.relative_to(context.run_paths.run_dir))
    except ValueError:
        return str(path)


def _resolve_run_path(context: StageContext, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else context.run_paths.run_dir / path


def _audio_duration(context: StageContext, path: Path) -> float:
    if not _available_file(path):
        return 0.0
    try:
        payload = probe_json(
            [
                context.config["pipeline"]["ffprobe_bin"],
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


def _load_edit_plan_sections(context: StageContext) -> list[dict[str, Any]]:
    if not context.run_paths.lecture_edit_plan_path.exists():
        return []
    sections: list[dict[str, Any]] = []
    for block in load_lecture_edit_plan(context.run_paths.lecture_edit_plan_path):
        text_path = _resolve_run_path(context, block.narration_text_path)
        audio_path = _resolve_run_path(context, block.narration_audio_path)
        if not text_path or not text_path.exists() or not audio_path:
            continue
        text = _clean_for_voice(text_path.read_text(encoding="utf-8"))
        if not text:
            continue
        sections.append(
            {
                "heading": block.block_id,
                "text": text,
                "block_id": block.block_id,
                "block_type": block.block_type,
                "text_path": text_path,
                "audio_path": audio_path,
                "estimated_duration_sec": block.output_duration_sec,
                "source_script_chunk_id": block.script_chunk_id,
            }
        )
    return sections


def _update_edit_plan_audio_durations(context: StageContext, sections: list[dict[str, Any]]) -> None:
    if not context.run_paths.lecture_edit_plan_path.exists():
        return
    payload = read_json(context.run_paths.lecture_edit_plan_path)
    if not isinstance(payload, dict):
        return
    blocks = payload.get("blocks", [])
    if not isinstance(blocks, list):
        return
    durations_by_block = {
        str(section["block_id"]): _audio_duration(context, Path(section["audio_path"]))
        for section in sections
        if section.get("block_id") and section.get("audio_path")
    }
    for block in blocks:
        if not isinstance(block, dict):
            continue
        duration = durations_by_block.get(str(block.get("block_id")))
        if not duration:
            continue
        block["measured_audio_duration_sec"] = round(duration, 3)
        if block.get("block_type") == "walkthrough":
            source_start = float(block.get("source_start") or 0.0)
            source_end = float(block.get("source_end") or source_start)
            block["output_duration_sec"] = round(max(source_end - source_start, duration), 3)
        else:
            block["output_duration_sec"] = round(duration, 3)
    payload["measured_audio_block_count"] = sum(1 for value in durations_by_block.values() if value > 0)
    payload["estimated_output_duration_sec"] = round(
        sum(float(block.get("output_duration_sec", 0.0) or 0.0) for block in blocks if isinstance(block, dict)),
        3,
    )
    write_json(context.run_paths.lecture_edit_plan_path, payload)


def _prepare_voice(context: StageContext) -> dict[str, Any]:
    manifest = load_manifest(context.run_paths.manifest_path)
    voice_config = context.config["voice"]
    transcript_path = context.run_paths.lecture_ready_transcript_path
    max_chunk_chars = int(voice_config.get("max_chunk_chars", 850))
    edit_plan_sections = _load_edit_plan_sections(context)
    using_edit_plan = bool(edit_plan_sections)
    if using_edit_plan:
        sections: list[dict[str, Any]] = edit_plan_sections
    else:
        raw_sections = _load_sections(transcript_path)
        sections = []
        for section in raw_sections:
            parts = _split_voice_text(section["text"], max_chunk_chars)
            for part_index, part in enumerate(parts, start=1):
                heading = section["heading"] if len(parts) == 1 else f"{section['heading']} part {part_index:02d}"
                sections.append({"heading": heading, "text": part})
    split_transcript_path = context.run_paths.audio_dir / "voice_ready_split_transcript.md"
    _prepare_split_transcript(sections, split_transcript_path)
    script_chunks = load_script_chunks(context.run_paths.script_chunks_path)

    ref_audio = context.source_inputs.voice_ref_audio or _resolve_repo_path(context, voice_config.get("default_ref_audio"))
    ref_text = context.source_inputs.voice_ref_text or _resolve_repo_path(context, voice_config.get("default_ref_text"))
    explicit_reference_used = bool(context.source_inputs.voice_ref_audio)

    chunk_dir = context.run_paths.audio_blocks_dir if using_edit_plan else context.run_paths.audio_dir / "chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[dict[str, Any]] = []
    for index, section in enumerate(sections, start=1):
        chunk_id = str(section.get("block_id") or f"voice_chunk_{index:05d}")
        chunk_path = Path(section["text_path"]) if using_edit_plan and section.get("text_path") else chunk_dir / f"{chunk_id}.txt"
        if not chunk_path.exists():
            chunk_path.write_text(str(section["text"]) + "\n", encoding="utf-8")
        audio_path = Path(section["audio_path"]) if using_edit_plan and section.get("audio_path") else None
        source_chunk = script_chunks[index - 1] if index <= len(script_chunks) else None
        existing_audio_duration = _audio_duration(context, audio_path) if audio_path else 0.0
        chunks.append(
            {
                "chunk_id": chunk_id,
                "heading": section["heading"],
                "text_path": str(chunk_path),
                "audio_path": str(audio_path) if audio_path else None,
                "block_id": section.get("block_id"),
                "block_type": section.get("block_type"),
                "char_count": len(str(section["text"])),
                "word_count": len(str(section["text"]).split()),
                "text_sha256": hashlib.sha256(str(section["text"]).encode("utf-8")).hexdigest(),
                "generation_status": "generated" if existing_audio_duration else "pending",
                "source_script_chunk_id": section.get("source_script_chunk_id") or (source_chunk.chunk_id if source_chunk else None),
                "estimated_duration_sec": section.get("estimated_duration_sec") or (source_chunk.estimated_duration_sec if source_chunk else None),
                "audio_duration_sec": round(existing_audio_duration, 3) if existing_audio_duration else None,
            }
        )

    ref_audio_exists = bool(ref_audio and ref_audio.exists())
    ref_text_exists = bool(ref_text and ref_text.exists())
    blocked_reasons: list[str] = []
    if not sections:
        blocked_reasons.append("missing voice-ready transcript sections")
    if voice_config.get("require_explicit_reference") and not explicit_reference_used:
        blocked_reasons.append("explicit voice reference audio was not provided for this run")
    if not ref_audio_exists:
        blocked_reasons.append("reference audio is missing")
    if not ref_text_exists:
        blocked_reasons.append("reference transcript is missing")

    python_bin = _resolve_repo_path(context, voice_config.get("python_bin"))
    generator = context.repo_root / "voice_cloning" / "qwen3_tts_local" / "generate_lecture_voice.py"
    generated_chunks_dir = context.run_paths.audio_dir / "lecture_voice_chunks"
    generation_command = [
        str(python_bin or voice_config.get("python_bin")),
        str(generator),
        "--script",
        str(split_transcript_path),
        "--output-dir",
        str(context.run_paths.audio_dir),
        "--chunks-dir",
        str(generated_chunks_dir),
        "--final-wav",
        str(context.run_paths.narration_path),
    ]
    if ref_audio:
        generation_command.extend(["--ref-audio", str(ref_audio)])
    if ref_text:
        generation_command.extend(["--ref-text", str(ref_text)])
    if voice_config.get("language"):
        generation_command.extend(["--language", str(voice_config["language"])])

    status = "ready" if not blocked_reasons else "blocked"
    voice_manifest = {
        "run_id": manifest.run_id,
        "status": status,
        "generation_requested": context.source_inputs.generate_voice,
        "blocked_reasons": blocked_reasons,
        "provider": voice_config.get("provider"),
        "sample_rate": voice_config.get("sample_rate"),
        "language": voice_config.get("language"),
        "edit_plan_path": str(context.run_paths.lecture_edit_plan_path) if using_edit_plan else None,
        "using_edit_plan_blocks": using_edit_plan,
        "transcript_path": str(transcript_path),
        "split_transcript_path": str(split_transcript_path),
        "max_chunk_chars": max_chunk_chars,
        "narration_path": str(context.run_paths.narration_path),
        "generated_narration_exists": _available_file(context.run_paths.narration_path),
        "reference": {
            "audio_path": str(ref_audio) if ref_audio else None,
            "text_path": str(ref_text) if ref_text else None,
            "audio_exists": ref_audio_exists,
            "text_exists": ref_text_exists,
            "explicit_reference_used": explicit_reference_used,
        },
        "chunks": chunks,
        "pronunciation_replacements": PRONUNCIATION_REPLACEMENTS,
        "generation_command": generation_command,
        "quality_checks": {
            "chunk_count": len(chunks),
            "max_chunk_chars": max((chunk["char_count"] for chunk in chunks), default=0),
            "all_chunks_under_max_chars": all(chunk["char_count"] <= max_chunk_chars for chunk in chunks),
            "all_edit_blocks_have_audio": all(_available_file(Path(str(chunk["audio_path"]))) for chunk in chunks if chunk.get("audio_path"))
            if using_edit_plan
            else None,
            "reference_ready": ref_audio_exists and ref_text_exists,
        },
    }

    if context.source_inputs.generate_voice:
        if blocked_reasons:
            write_json(context.run_paths.narration_manifest_path, voice_manifest)
            record_artifact(context.database_path, manifest.run_id, "narration_manifest", context.run_paths.narration_manifest_path)
            record_artifact(context.database_path, manifest.run_id, "voice_split_transcript", split_transcript_path)
            raise RuntimeError("Voice generation requested but blocked: " + "; ".join(blocked_reasons))
        try:
            command_result = run_command(generation_command, cwd=context.repo_root)
        except CommandError as exc:
            voice_manifest["status"] = "failed"
            voice_manifest["generation_error"] = str(exc)
            write_json(context.run_paths.narration_manifest_path, voice_manifest)
            record_artifact(context.database_path, manifest.run_id, "narration_manifest", context.run_paths.narration_manifest_path)
            raise RuntimeError(f"Voice generation failed: {exc}") from exc

        if using_edit_plan:
            for index, chunk in enumerate(chunks, start=1):
                target_audio = Path(str(chunk["audio_path"]))
                generated_chunk = generated_chunks_dir / f"section_{index:02d}.wav"
                if _available_file(generated_chunk):
                    target_audio.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(generated_chunk, target_audio)

        generated_audio_exists = _available_file(context.run_paths.narration_path)
        block_audio_complete = all(_available_file(Path(str(chunk["audio_path"]))) for chunk in chunks if chunk.get("audio_path")) if using_edit_plan else True
        voice_manifest["status"] = "generated" if generated_audio_exists and block_audio_complete else "failed"
        voice_manifest["generated_narration_exists"] = generated_audio_exists
        voice_manifest["generation_result"] = {
            "returncode": command_result.returncode,
            "stdout_tail": _tail(command_result.stdout),
            "stderr_tail": _tail(command_result.stderr),
        }
        voice_manifest["audio_quality"] = _audio_quality(context, context.run_paths.narration_path)
        for chunk in chunks:
            audio_path = Path(str(chunk["audio_path"])) if chunk.get("audio_path") else None
            audio_duration = _audio_duration(context, audio_path) if audio_path else 0.0
            chunk["generation_status"] = "generated" if generated_audio_exists and (not using_edit_plan or audio_duration) else "failed"
            chunk["audio_duration_sec"] = round(audio_duration, 3) if audio_duration else None
        voice_manifest["quality_checks"]["all_edit_blocks_have_audio"] = block_audio_complete if using_edit_plan else None
        _update_edit_plan_audio_durations(context, sections)
        if not generated_audio_exists or not block_audio_complete:
            write_json(context.run_paths.narration_manifest_path, voice_manifest)
            record_artifact(context.database_path, manifest.run_id, "narration_manifest", context.run_paths.narration_manifest_path)
            raise RuntimeError("Voice generation completed without creating all required narration audio files.")
    else:
        _update_edit_plan_audio_durations(context, sections)

    write_json(context.run_paths.narration_manifest_path, voice_manifest)
    record_artifact(context.database_path, manifest.run_id, "narration_manifest", context.run_paths.narration_manifest_path)
    record_artifact(context.database_path, manifest.run_id, "voice_split_transcript", split_transcript_path)
    return {
        "status": voice_manifest["status"],
        "generation_requested": context.source_inputs.generate_voice,
        "generated_narration_exists": voice_manifest["generated_narration_exists"],
        "chunk_count": len(chunks),
        "using_edit_plan_blocks": using_edit_plan,
        "blocked_reasons": blocked_reasons,
        "narration_manifest_path": str(context.run_paths.narration_manifest_path),
        "split_transcript_path": str(split_transcript_path),
        "narration_path": str(context.run_paths.narration_path),
    }


def run(context: StageContext) -> dict[str, object]:
    return run_component(
        context,
        "17_voice_generation",
        {
            "lecture_ready_transcript_path": str(context.run_paths.lecture_ready_transcript_path),
            "script_chunks_path": str(context.run_paths.script_chunks_path),
            "voice_ref_audio": str(context.source_inputs.voice_ref_audio) if context.source_inputs.voice_ref_audio else None,
            "voice_ref_text": str(context.source_inputs.voice_ref_text) if context.source_inputs.voice_ref_text else None,
            "generate_voice": context.source_inputs.generate_voice,
        },
        lambda: _prepare_voice(context),
    )
