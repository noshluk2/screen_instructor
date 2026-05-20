from __future__ import annotations

import contextlib
import hashlib
import json
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from screen_instructor.components import ensure_component_manifest
from screen_instructor.jsonio import read_json, read_jsonl, write_json
from screen_instructor.stages import (
    assemble,
    classify,
    changes,
    collect_sources,
    concepts,
    evaluate,
    events,
    extract_code,
    extract_ros,
    extract_terminal,
    graph,
    ingest,
    ocr,
    plan,
    regions,
    review,
    sample,
    script,
    segment,
    timeline,
    voice,
)
from screen_instructor.stages.common import SourceInputs, StageContext, build_stage_context
from screen_instructor.stages.write import run as write_stage


StageRunner = Callable[..., dict[str, object]]

PIPELINE_ORDER = (
    "ingest",
    "segment",
    "sample",
    "regions",
    "ocr",
    "classify",
    "changes",
    "events",
    "timeline",
    "concepts",
    "plan",
    "script",
    "graph",
    "write",
    "voice",
    "assemble",
    "evaluate",
)




DEBUG_STAGE_ORDER = (
    "collect_sources",
    "extract_terminal",
    "extract_code",
    "extract_ros",
)


STAGE_INPUT_ARTIFACTS: dict[str, tuple[str, ...]] = {
    "collect_sources": ("manifest_path",),
    "segment": ("manifest_path", "media_manifest_path", "source_audio_manifest_path"),
    "sample": ("manifest_path", "segments_path"),
    "regions": ("frame_manifest_path",),
    "ocr": ("frame_manifest_path", "regions_path"),
    "classify": ("frame_manifest_path", "ocr_path"),
    "changes": ("frame_manifest_path", "labels_path", "ocr_path"),
    "events": ("changes_path", "labels_path", "ocr_path"),
    "extract_terminal": ("source_bundle_path",),
    "extract_code": ("source_bundle_path",),
    "extract_ros": ("source_bundle_path",),
    "timeline": ("events_path", "ocr_path", "terminal_commands_path", "code_snapshot_path", "ros_snapshots_path"),
    "concepts": ("lecture_timeline_path",),
    "plan": ("lecture_timeline_path", "concept_requests_path"),
    "script": ("lecture_timeline_path", "lecture_plan_path", "concept_requests_path"),
    "graph": ("events_path",),
    "write": ("events_path", "graph_path"),
    "voice": ("lecture_ready_transcript_path", "script_chunks_path", "lecture_edit_plan_path"),
    "assemble": (
        "manifest_path",
        "narration_manifest_path",
        "narration_path",
        "lecture_edit_plan_path",
        "source_audio_manifest_path",
    ),
}

STAGE_ARTIFACTS = {
    "ingest": ("manifest_path", "media_manifest_path", "source_audio_manifest_path"),
    "collect_sources": ("source_bundle_path",),
    "segment": ("segments_path",),
    "sample": ("frame_manifest_path",),
    "regions": ("regions_path",),
    "ocr": ("ocr_path", "ocr_quality_report_path"),
    "classify": ("labels_path",),
    "changes": ("changes_path",),
    "events": ("events_path", "vlm_observations_path"),
    "extract_terminal": ("terminal_commands_path", "terminal_chunks_path"),
    "extract_code": ("code_snapshot_path", "git_diff_summary_path"),
    "extract_ros": ("ros_snapshots_path", "rviz_state_path", "gazebo_state_path"),
    "timeline": ("lecture_timeline_path",),
    "concepts": ("concept_requests_path",),
    "plan": ("lecture_plan_path",),
    "script": (
        "lecture_segments_path",
        "teaching_notes_path",
        "script_generation_context_path",
        "lecture_edit_plan_path",
        "lecture_script_path",
        "lecture_ready_transcript_path",
        "script_chunks_path",
        "subtitles_path",
    ),
    "graph": ("graph_path",),
    "write": ("chapter_summary_path", "objective_path", "conceptual_path", "final_transcript_path"),
    "evaluate": ("quality_report_path",),
    "voice": ("narration_manifest_path", "narration_path"),
    "assemble": ("timing_qa_path", "render_manifest_path", "final_lecture_path"),
    "review": (),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_json(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except TypeError:
        if isinstance(value, dict):
            return {str(key): _safe_json(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [_safe_json(item) for item in value]
        return str(value)


def _artifact_record(path: Path) -> dict[str, object]:
    record: dict[str, object] = {
        "path": str(path),
        "exists": path.exists(),
    }
    if not path.exists():
        return record
    record["size_bytes"] = path.stat().st_size
    suffix = path.suffix.lower()
    try:
        if suffix == ".jsonl":
            record["record_count"] = len(read_jsonl(path))
        elif suffix == ".json":
            payload = read_json(path)
            if isinstance(payload, list):
                record["record_count"] = len(payload)
            elif isinstance(payload, dict):
                record["keys"] = sorted(str(key) for key in payload.keys())[:30]
        elif suffix in {".md", ".srt", ".txt", ".log"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            record["line_count"] = len(text.splitlines())
            record["char_count"] = len(text)
    except Exception as exc:  # pragma: no cover - diagnostic path only
        record["inspect_error"] = f"{exc.__class__.__name__}: {exc}"
    return record


def _stage_artifacts(context: StageContext, stage_name: str) -> dict[str, dict[str, object]]:
    artifacts: dict[str, dict[str, object]] = {}
    for attribute in STAGE_ARTIFACTS.get(stage_name, ()):
        path = getattr(context.run_paths, attribute)
        artifacts[attribute] = _artifact_record(path)
    return artifacts


def _load_stage_summary(context: StageContext) -> dict[str, Any]:
    if not context.run_paths.stage_summary_path.exists():
        return {"run_id": context.run_paths.run_id, "updated_at": _utc_now(), "stages": {}}
    try:
        payload = read_json(context.run_paths.stage_summary_path)
    except Exception:
        return {"run_id": context.run_paths.run_id, "updated_at": _utc_now(), "stages": {}}
    if isinstance(payload, dict):
        payload.setdefault("run_id", context.run_paths.run_id)
        payload.setdefault("stages", {})
        return payload
    return {"run_id": context.run_paths.run_id, "updated_at": _utc_now(), "stages": {}}


def _write_stage_summary(context: StageContext, stage_name: str, entry: dict[str, Any]) -> None:
    summary = _load_stage_summary(context)
    summary["updated_at"] = _utc_now()
    stages = summary.setdefault("stages", {})
    if isinstance(stages, dict):
        stages[stage_name] = entry
    write_json(context.run_paths.stage_summary_path, summary)



def _read_cache(context: StageContext) -> dict[str, Any]:
    if not context.run_paths.stage_cache_path.exists():
        return {"run_id": context.run_paths.run_id, "stages": {}}
    try:
        payload = read_json(context.run_paths.stage_cache_path)
    except Exception:
        return {"run_id": context.run_paths.run_id, "stages": {}}
    if isinstance(payload, dict):
        payload.setdefault("run_id", context.run_paths.run_id)
        payload.setdefault("stages", {})
        return payload
    return {"run_id": context.run_paths.run_id, "stages": {}}


def _write_cache(context: StageContext, stage_name: str, signature: str, result: dict[str, object]) -> None:
    cache = _read_cache(context)
    stages = cache.setdefault("stages", {})
    if isinstance(stages, dict):
        stages[stage_name] = {
            "signature": signature,
            "updated_at": _utc_now(),
            "outputs": _safe_json(result),
            "artifacts": _stage_artifacts(context, stage_name),
        }
    write_json(context.run_paths.stage_cache_path, cache)


def _path_signature(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"path": str(path), "exists": False}
    if path.name == "manifest.json":
        try:
            payload = read_json(path)
        except Exception:
            payload = {}
        if isinstance(payload, dict):
            return {
                "path": str(path),
                "exists": True,
                "video_fingerprint": payload.get("video_fingerprint"),
                "source_video_path": payload.get("source_video_path"),
            }
    if path.name in {"media_manifest.json", "source_audio_manifest.json", "narration_manifest.json"}:
        try:
            payload = read_json(path)
        except Exception:
            payload = {}
        if isinstance(payload, dict):
            return {
                "path": str(path),
                "exists": True,
                "status": payload.get("status"),
                "video_fingerprint": payload.get("video_fingerprint"),
                "audio_strategy": payload.get("audio_strategy"),
                "chunk_count": len(payload.get("chunks", [])) if isinstance(payload.get("chunks"), list) else None,
            }
    stat = path.stat()
    return {
        "path": str(path),
        "exists": True,
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def _stage_signature(context: StageContext, stage_name: str) -> str:
    inputs = []
    for attribute in STAGE_INPUT_ARTIFACTS.get(stage_name, ()):
        inputs.append({attribute: _path_signature(getattr(context.run_paths, attribute))})
    manifest_fingerprint = ""
    if context.run_paths.manifest_path.exists():
        try:
            manifest_payload = read_json(context.run_paths.manifest_path)
            if isinstance(manifest_payload, dict):
                manifest_fingerprint = str(manifest_payload.get("video_fingerprint", ""))
        except Exception:
            manifest_fingerprint = ""
    payload = {
        "stage": stage_name,
        "stage_version": 1,
        "video_fingerprint": manifest_fingerprint,
        "config": _safe_json(context.config),
        "source_inputs": context.source_inputs.to_dict(),
        "inputs": inputs,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _cache_hit(context: StageContext, stage_name: str, signature: str) -> dict[str, object] | None:
    if stage_name == "ingest":
        return None
    artifacts = _stage_artifacts(context, stage_name)
    if not artifacts or not all(record.get("exists") for record in artifacts.values()):
        return None
    cache = _read_cache(context)
    stages = cache.get("stages", {})
    entry = stages.get(stage_name) if isinstance(stages, dict) else None
    if not isinstance(entry, dict) or entry.get("signature") != signature:
        return None
    outputs = entry.get("outputs")
    return outputs if isinstance(outputs, dict) else {"cache_hit": True}


def run_stage(
    context: StageContext,
    stage_name: str,
    video_path: Path | None = None,
    force: bool = False,
) -> dict[str, object]:
    dispatch: dict[str, StageRunner] = {
        "ingest": ingest.run,
        "collect_sources": collect_sources.run,
        "segment": segment.run,
        "sample": sample.run,
        "regions": regions.run,
        "ocr": ocr.run,
        "classify": classify.run,
        "changes": changes.run,
        "events": events.run,
        "extract_terminal": extract_terminal.run,
        "extract_code": extract_code.run,
        "extract_ros": extract_ros.run,
        "timeline": timeline.run,
        "concepts": concepts.run,
        "plan": plan.run,
        "script": script.run,
        "graph": graph.run,
        "write": write_stage,
        "evaluate": evaluate.run,
        "voice": voice.run,
        "assemble": assemble.run,
        "review": review.run,
    }
    try:
        runner = dispatch[stage_name]
    except KeyError as exc:
        raise ValueError(f"Unknown stage: {stage_name}") from exc
    if stage_name == "ingest" and video_path is None:
        raise ValueError("Ingest requires --video.")
    ensure_component_manifest(context)
    signature = _stage_signature(context, stage_name)
    cached_result = None if force else _cache_hit(context, stage_name, signature)
    if cached_result is not None:
        started_at = _utc_now()
        entry = {
            "stage": stage_name,
            "status": "cached",
            "started_at": started_at,
            "ended_at": started_at,
            "duration_sec": 0.0,
            "result": _safe_json(cached_result),
            "artifacts": _stage_artifacts(context, stage_name),
            "log_path": str(context.run_paths.logs_dir / f"{stage_name}.log"),
            "cache_signature": signature,
        }
        _write_stage_summary(context, stage_name, entry)
        return {**cached_result, "cache_hit": True}

    start = time.perf_counter()
    started_at = _utc_now()
    log_path = context.run_paths.logs_dir / f"{stage_name}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {}
    status = "pass"
    error: dict[str, object] | None = None

    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n=== {stage_name} start {started_at} ===\n")
        log.write(json.dumps({"stage": stage_name, "video_path": str(video_path) if video_path else None}, sort_keys=True))
        log.write("\n")
        try:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                if stage_name == "ingest":
                    result = runner(context, video_path)
                else:
                    result = runner(context)
        except Exception as exc:
            status = "fail"
            error = {
                "type": exc.__class__.__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            log.write("\n--- exception ---\n")
            log.write(error["traceback"])
        finally:
            duration = round(time.perf_counter() - start, 3)
            ended_at = _utc_now()
            entry = {
                "stage": stage_name,
                "status": status,
                "started_at": started_at,
                "ended_at": ended_at,
                "duration_sec": duration,
                "result": _safe_json(result),
                "artifacts": _stage_artifacts(context, stage_name),
                "log_path": str(log_path),
                "cache_forced": force,
            }
            if error:
                entry["error"] = error
            else:
                entry["cache_signature"] = signature
                _write_cache(context, stage_name, signature, result)
            log.write("\n--- stage_result ---\n")
            log.write(json.dumps(entry, indent=2, sort_keys=True))
            log.write("\n")
            _write_stage_summary(context, stage_name, entry)

    if error:
        raise RuntimeError(f"Stage {stage_name} failed: {error['type']}: {error['message']}")
    return result


def build_context(start: Path, run_id: str, source_inputs: SourceInputs | None = None) -> StageContext:
    return build_stage_context(start, run_id, source_inputs)


def run_full_pipeline(
    context: StageContext,
    video_path: Path,
    stages: tuple[str, ...] = PIPELINE_ORDER,
    force_stages: set[str] | None = None,
) -> dict[str, dict[str, object]]:
    results: dict[str, dict[str, object]] = {}
    forced = force_stages or set()
    for stage_name in stages:
        results[stage_name] = run_stage(
            context,
            stage_name,
            video_path if stage_name == "ingest" else None,
            force=stage_name in forced,
        )
    return results
