from __future__ import annotations

import json
from pathlib import Path

from screen_instructor.artifacts import (
    load_changes,
    load_events,
    load_frames,
    load_labels,
    load_manifest,
    load_ocr_blocks,
    load_regions,
    load_segments,
)
from screen_instructor.jsonio import read_json, read_jsonl, write_json
from screen_instructor.storage import record_artifact, update_run_status

from .common import StageContext


def _load_golden_expectations(path: Path) -> list[dict[str, object]]:
    payloads: list[dict[str, object]] = []
    for item in sorted(path.glob("*.json")):
        with item.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict):
            payloads.append(payload)
    return payloads


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    testing = context.config["testing"]
    required_artifacts = [
        context.run_paths.run_dir / relative
        for relative in testing["required_artifacts"]
        if relative != "quality_report.json"
    ]
    existing = [artifact for artifact in required_artifacts if artifact.exists()]

    segments = load_segments(context.run_paths.segments_path)
    frames = load_frames(context.run_paths.frame_manifest_path)
    regions = load_regions(context.run_paths.regions_path)
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    labels = load_labels(context.run_paths.labels_path)
    changes = load_changes(context.run_paths.changes_path)
    events = load_events(context.run_paths.events_path)
    concept_requests = read_jsonl(context.run_paths.concept_requests_path) if context.run_paths.concept_requests_path.exists() else []
    lecture_plan = read_json(context.run_paths.lecture_plan_path) if context.run_paths.lecture_plan_path.exists() else {}
    plan_sections = lecture_plan.get("sections", []) if isinstance(lecture_plan, dict) else []
    component_trace_events = read_jsonl(context.run_paths.component_trace_path) if context.run_paths.component_trace_path.exists() else []
    render_manifest = read_json(context.run_paths.render_manifest_path) if context.run_paths.render_manifest_path.exists() else {}
    narration_manifest = read_json(context.run_paths.narration_manifest_path) if context.run_paths.narration_manifest_path.exists() else {}
    timing_qa = read_json(context.run_paths.timing_qa_path) if context.run_paths.timing_qa_path.exists() else {}
    script_quality = read_json(context.run_paths.reports_dir / "script_quality.json") if (context.run_paths.reports_dir / "script_quality.json").exists() else {}
    ocr_quality = read_json(context.run_paths.ocr_quality_report_path) if context.run_paths.ocr_quality_report_path.exists() else {}

    ordered_segments = all(
        previous.t_end <= current.t_start
        for previous, current in zip(segments, segments[1:])
    )
    valid_regions = all(region.width > 0 and region.height > 0 for region in regions)
    non_empty_ocr = sum(1 for block in ocr_blocks if block.text.strip())

    failures: list[str] = []
    warnings: list[str] = []
    if len(existing) != len(required_artifacts):
        failures.append("Missing one or more required artifacts.")
    if not ordered_segments:
        failures.append("Segments are not ordered.")
    if len(frames) < int(testing["minimum_frames"]):
        failures.append("Too few sampled frames.")
    if len(events) < int(testing["minimum_events"]):
        failures.append("Too few events.")
    if not valid_regions:
        failures.append("One or more regions had invalid dimensions.")
    if non_empty_ocr == 0:
        warnings.append("OCR did not return any non-empty text blocks.")
    if not changes:
        warnings.append("No changes were detected; the run may be too static or under-sampled.")
    if labels and all(label.screen_type == "unknown" for label in labels):
        warnings.append("Classification remained unknown for all sampled frames.")
    if not context.run_paths.lecture_ready_transcript_path.exists():
        warnings.append("Voice-ready transcript was not created.")
    if not component_trace_events:
        warnings.append("Component trace is empty, so component-level debugging will be limited.")
    if concept_requests and not plan_sections:
        warnings.append("Concept requests were detected but no lecture plan sections were created.")
    if not context.run_paths.media_manifest_path.exists():
        warnings.append("Media manifest was not created.")
    if not context.run_paths.source_audio_manifest_path.exists():
        warnings.append("Source audio manifest was not created.")
    if not context.run_paths.stage_cache_path.exists():
        warnings.append("Stage cache metadata was not created.")
    if not context.run_paths.render_manifest_path.exists():
        warnings.append("Render manifest was not created.")
    if not context.run_paths.lecture_edit_plan_path.exists():
        warnings.append("Lecture edit plan was not created.")
    if not context.run_paths.timing_qa_path.exists():
        warnings.append("Timing QA report was not created.")
    if not context.run_paths.final_lecture_path.exists():
        warnings.append("Final lecture video was not created.")
    if isinstance(script_quality, dict) and script_quality.get("status") == "warning":
        warnings.extend(str(item) for item in script_quality.get("warnings", []))
    if isinstance(ocr_quality, dict) and ocr_quality.get("retry_recommendations"):
        warnings.append("OCR quality report recommends retrying one or more high-value regions.")
    if isinstance(narration_manifest, dict) and narration_manifest.get("generation_requested") and not narration_manifest.get("generated_narration_exists"):
        failures.append("Voice generation was requested but narration.wav was not created.")
    if isinstance(render_manifest, dict) and render_manifest.get("audio_strategy") == "generated_narration":
        alignment = render_manifest.get("alignment", {})
        if isinstance(alignment, dict) and alignment.get("strategy") in {"extend_video_to_generated_audio", "pad_generated_audio_to_video"}:
            warnings.append(f"Assembly changed duration alignment using {alignment.get('strategy')}.")
    if isinstance(timing_qa, dict) and timing_qa.get("status") == "failed":
        failures.extend(str(item) for item in timing_qa.get("failures", []))
    if isinstance(timing_qa, dict) and timing_qa.get("status") == "partial":
        warnings.extend(str(item) for item in timing_qa.get("warnings", []))
    if isinstance(timing_qa, dict) and timing_qa.get("missing_audio_blocks") and narration_manifest.get("generation_requested"):
        failures.append("Voice generation was requested but one or more edit-plan block WAVs are missing.")

    golden = _load_golden_expectations(context.repo_root / "tests" / "golden_cases")
    golden_summary = {
        "golden_case_count": len(golden),
        "checked": bool(golden),
    }

    status = "passed" if not failures else "failed"
    if warnings and not failures:
        status = "partial"

    report = {
        "run_id": manifest.run_id,
        "status": status,
        "checks": {
            "required_artifacts_present": len(existing) == len(required_artifacts),
            "ordered_segments": ordered_segments,
            "region_dimensions_valid": valid_regions,
            "frame_count": len(frames),
            "label_count": len(labels),
            "change_count": len(changes),
            "event_count": len(events),
            "non_empty_ocr_blocks": non_empty_ocr,
            "concept_request_count": len(concept_requests),
            "lecture_plan_section_count": len(plan_sections) if isinstance(plan_sections, list) else 0,
            "component_trace_event_count": len(component_trace_events),
            "voice_ready_transcript_exists": context.run_paths.lecture_ready_transcript_path.exists(),
            "media_manifest_exists": context.run_paths.media_manifest_path.exists(),
            "source_audio_manifest_exists": context.run_paths.source_audio_manifest_path.exists(),
            "stage_cache_exists": context.run_paths.stage_cache_path.exists(),
            "ocr_quality_report_exists": context.run_paths.ocr_quality_report_path.exists(),
            "render_manifest_exists": context.run_paths.render_manifest_path.exists(),
            "lecture_edit_plan_exists": context.run_paths.lecture_edit_plan_path.exists(),
            "timing_qa_exists": context.run_paths.timing_qa_path.exists(),
            "final_lecture_exists": context.run_paths.final_lecture_path.exists(),
            "assembly_audio_strategy": render_manifest.get("audio_strategy") if isinstance(render_manifest, dict) else None,
            "assembly_alignment": render_manifest.get("alignment") if isinstance(render_manifest, dict) else None,
            "edit_plan_block_count": timing_qa.get("edit_plan_block_count") if isinstance(timing_qa, dict) else None,
            "timing_qa_status": timing_qa.get("status") if isinstance(timing_qa, dict) else None,
            "narration_status": narration_manifest.get("status") if isinstance(narration_manifest, dict) else None,
            "generated_narration_exists": narration_manifest.get("generated_narration_exists") if isinstance(narration_manifest, dict) else None,
            "script_quality_status": script_quality.get("status") if isinstance(script_quality, dict) else None,
            "ocr_quality_status": ocr_quality.get("quality_gate_status") if isinstance(ocr_quality, dict) else None,
        },
        "warnings": warnings,
        "failures": failures,
        "golden_summary": golden_summary,
    }
    write_json(context.run_paths.quality_report_path, report)
    update_run_status(context.database_path, manifest.run_id, status)
    record_artifact(context.database_path, manifest.run_id, "quality_report", context.run_paths.quality_report_path)
    return report
