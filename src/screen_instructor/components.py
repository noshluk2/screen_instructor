from __future__ import annotations

import contextlib
import json
import time
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from screen_instructor.jsonio import read_json, write_json
from screen_instructor.stages.common import StageContext


ComponentRunner = Callable[[], dict[str, Any]]


@dataclass(slots=True)
class ComponentSpec:
    component_id: str
    order: int
    name: str
    stage: str
    purpose: str
    inputs: list[str]
    outputs: list[str]
    quality_controls: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


COMPONENT_SPECS: tuple[ComponentSpec, ...] = (
    ComponentSpec(
        component_id="01_input_intake",
        order=1,
        name="Input Intake",
        stage="ingest",
        purpose="Accept one screen-recording video for the default product pipeline.",
        inputs=["source video"],
        outputs=["manifest.json", "video fingerprint"],
        quality_controls=["validate source path", "reject unreadable videos", "preserve video fingerprint"],
    ),
    ComponentSpec(
        component_id="02_media_normalization",
        order=2,
        name="Media Normalization",
        stage="ingest",
        purpose="Probe the recording so downstream components can reason about time, resolution, and audio.",
        inputs=["source video"],
        outputs=["media/media_manifest.json", "audio/source_audio_manifest.json", "run workspace"],
        quality_controls=["duration/fps probe", "audio presence check", "explicit missing-audio manifest"],
    ),
    ComponentSpec(
        component_id="03_timeline_segmentation",
        order=3,
        name="Timeline Segmentation",
        stage="segment",
        purpose="Split long recordings into meaningful time windows.",
        inputs=["manifest.json"],
        outputs=["segments.json"],
        quality_controls=["ordered ranges", "minimum/maximum segment duration"],
    ),
    ComponentSpec(
        component_id="04_adaptive_sampling",
        order=4,
        name="Adaptive Sampling",
        stage="sample",
        purpose="Extract representative frames around visible lecture changes.",
        inputs=["segments.json", "source video"],
        outputs=["frame_manifest.jsonl", "frames/"],
        quality_controls=["sample density", "representative frame coverage"],
    ),
    ComponentSpec(
        component_id="05_region_ocr",
        order=5,
        name="Region And OCR Extraction",
        stage="regions/ocr",
        purpose="Recover visible text and screen layout from sampled frames.",
        inputs=["frame_manifest.jsonl", "frames/"],
        outputs=["regions.jsonl", "ocr_blocks.jsonl", "crops/"],
        quality_controls=["region dimensions", "OCR confidence", "raw crop retention"],
    ),
    ComponentSpec(
        component_id="06_video_context",
        order=6,
        name="Video-Only Context Extraction",
        stage="timeline/events",
        purpose="Attach context recovered from visible screen evidence without requiring external source files.",
        inputs=["visible OCR text", "visible regions", "screen labels"],
        outputs=["video-derived timeline context", "optional debug sources/* when explicitly requested"],
        quality_controls=["no external source dependency", "uncertain visible evidence flagged", "debug source stages excluded from default run"],
    ),
    ComponentSpec(
        component_id="07_screen_classifier",
        order=7,
        name="Screen State Classifier",
        stage="classify",
        purpose="Label the active screen so narration can match code, terminal, RViz, Gazebo, or mixed desktop.",
        inputs=["frame_manifest.jsonl", "ocr_blocks.jsonl"],
        outputs=["frame_labels.jsonl"],
        quality_controls=["classification confidence", "fallback label visibility"],
    ),
    ComponentSpec(
        component_id="08_event_detector",
        order=8,
        name="Change And Event Detector",
        stage="changes/events",
        purpose="Convert visual changes into semantic lecture events.",
        inputs=["changes.jsonl", "frame_labels.jsonl", "ocr_blocks.jsonl"],
        outputs=["events.jsonl"],
        quality_controls=["event grouping", "evidence references", "confidence"],
    ),
    ComponentSpec(
        component_id="09_evidence_graph",
        order=9,
        name="Evidence Graph",
        stage="graph/timeline",
        purpose="Track long-range entities, files, tools, and teaching state.",
        inputs=["events.jsonl", "video-derived context", "optional debug sources/*.jsonl"],
        outputs=["context_graph.json", "timeline/lecture_timeline.jsonl"],
        quality_controls=["temporal edges", "source links", "state snapshot"],
    ),
    ComponentSpec(
        component_id="10_concept_detector",
        order=10,
        name="Concept Detector",
        stage="concepts",
        purpose="Detect hidden concepts that should be explained before or during narration.",
        inputs=["timeline/lecture_timeline.jsonl"],
        outputs=["timeline/concept_requests.jsonl"],
        quality_controls=["beginner audience model", "already-explained memory", "priority"],
    ),
    ComponentSpec(
        component_id="11_lecture_planner",
        order=11,
        name="Lecture Planner",
        stage="plan",
        purpose="Decide teaching order, concept placement, and target pacing.",
        inputs=["lecture_timeline.jsonl", "concept_requests.jsonl"],
        outputs=["timeline/lecture_plan.json"],
        quality_controls=["concepts before use", "target duration", "section coverage"],
    ),
    ComponentSpec(
        component_id="12_video_controller",
        order=12,
        name="Video Controller Planner",
        stage="plan",
        purpose="Plan where video should play, pause, hold, or return from inserted explanations.",
        inputs=["lecture plan sections"],
        outputs=["video_control_timeline"],
        quality_controls=["pause reasons", "return timestamps", "no overlapping controls"],
    ),
    ComponentSpec(
        component_id="13_script_generator",
        order=13,
        name="Script Generator",
        stage="script",
        purpose="Write grounded, natural narration for the final lecture.",
        inputs=["lecture_timeline.jsonl", "lecture_plan.json", "concept_requests.jsonl"],
        outputs=["script/lecture_script.md", "script/script_chunks.jsonl", "script/lecture_ready_transcript.md", "timeline/lecture_edit_plan.json"],
        quality_controls=["no unsupported claims", "voice-ready phrasing", "timing estimate"],
    ),
    ComponentSpec(
        component_id="14_concept_explainer",
        order=14,
        name="Concept Explainer",
        stage="script",
        purpose="Generate short inserted explanations for concepts that old lectures used without enough setup.",
        inputs=["concept_requests.jsonl", "lecture_plan.json"],
        outputs=["concept explanation paragraphs"],
        quality_controls=["beginner clarity", "no repeated concepts", "grounded trigger evidence"],
    ),
    ComponentSpec(
        component_id="15_visual_explainer",
        order=15,
        name="Visual Explainer Surface",
        stage="future",
        purpose="Prepare inserted diagrams, holds, overlays, or whiteboard surfaces.",
        inputs=["concept explanations", "video control timeline"],
        outputs=["visuals/*.svg", "visuals/*.png"],
        quality_controls=["return point", "surface type", "diagram text budget"],
    ),
    ComponentSpec(
        component_id="16_review_quality",
        order=16,
        name="Review And Quality Scoring",
        stage="evaluate/review",
        purpose="Score whether the lecture is complete enough before rendering expensive voice.",
        inputs=["all previous artifacts"],
        outputs=["quality_report.json", "reports/review.html"],
        quality_controls=["artifact completeness", "concept coverage", "script readiness"],
    ),
    ComponentSpec(
        component_id="17_voice_generation",
        order=17,
        name="Voice Generation",
        stage="voice",
        purpose="Prepare and eventually synthesize section-by-section lecture audio in the instructor voice.",
        inputs=["timeline/lecture_edit_plan.json", "script/lecture_ready_transcript.md", "voice reference audio", "voice reference text"],
        outputs=["audio/narration_manifest.json", "audio/blocks/*.txt", "audio/blocks/*.wav", "audio/narration.wav"],
        quality_controls=["reference transcript match", "chunk size", "pronunciation normalization", "post-processing plan"],
    ),
    ComponentSpec(
        component_id="18_assembly_export",
        order=18,
        name="Assembly And Export",
        stage="assemble",
        purpose="Render an edit-plan lecture when block audio is available, otherwise keep the legacy source/video fallback.",
        inputs=["source video", "timeline/lecture_edit_plan.json", "audio/blocks/*.wav", "source video audio", "subtitles"],
        outputs=["render/final_lecture.mp4", "render/render_manifest.json", "reports/timing_qa.json"],
        quality_controls=["edit plan coverage", "planned pause timing", "source audio fallback", "video-only fallback", "render command trace"],
    ),
)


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
        if isinstance(value, Path):
            return str(value)
        return str(value)


def _component_spec(component_id: str) -> ComponentSpec:
    for spec in COMPONENT_SPECS:
        if spec.component_id == component_id:
            return spec
    raise ValueError(f"Unknown component: {component_id}")


def ensure_component_manifest(context: StageContext) -> None:
    write_json(
        context.run_paths.component_manifest_path,
        {
            "run_id": context.run_paths.run_id,
            "updated_at": _utc_now(),
            "components": [spec.to_dict() for spec in COMPONENT_SPECS],
        },
    )


def _load_component_summary(path: Path, run_id: str) -> dict[str, Any]:
    if not path.exists():
        return {"run_id": run_id, "updated_at": _utc_now(), "components": {}}
    try:
        payload = read_json(path)
    except Exception:
        return {"run_id": run_id, "updated_at": _utc_now(), "components": {}}
    if isinstance(payload, dict):
        payload.setdefault("run_id", run_id)
        payload.setdefault("components", {})
        return payload
    return {"run_id": run_id, "updated_at": _utc_now(), "components": {}}


def _append_trace(context: StageContext, event: dict[str, Any]) -> None:
    context.run_paths.component_trace_path.parent.mkdir(parents=True, exist_ok=True)
    with context.run_paths.component_trace_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(_safe_json(event), sort_keys=True))
        handle.write("\n")


def run_component(
    context: StageContext,
    component_id: str,
    inputs: dict[str, Any],
    runner: ComponentRunner,
) -> dict[str, Any]:
    ensure_component_manifest(context)
    spec = _component_spec(component_id)
    component_dir = context.run_paths.components_dir / component_id
    component_dir.mkdir(parents=True, exist_ok=True)
    log_path = component_dir / f"{component_id}.log"
    output_path = component_dir / "output.json"

    started_at = _utc_now()
    start = time.perf_counter()
    _append_trace(
        context,
        {
            "event": "start",
            "component_id": component_id,
            "name": spec.name,
            "stage": spec.stage,
            "timestamp": started_at,
            "inputs": inputs,
        },
    )

    status = "pass"
    result: dict[str, Any] = {}
    error: dict[str, Any] | None = None
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n=== {component_id} {spec.name} start {started_at} ===\n")
        log.write(json.dumps(_safe_json({"inputs": inputs}), indent=2, sort_keys=True))
        log.write("\n")
        try:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                result = runner()
        except Exception as exc:
            status = "fail"
            error = {
                "type": exc.__class__.__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            log.write("\n--- exception ---\n")
            log.write(error["traceback"])
        duration = round(time.perf_counter() - start, 3)
        ended_at = _utc_now()
        record: dict[str, Any] = {
            "component_id": component_id,
            "order": spec.order,
            "name": spec.name,
            "stage": spec.stage,
            "status": status,
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_sec": duration,
            "inputs": _safe_json(inputs),
            "outputs": _safe_json(result),
            "log_path": str(log_path),
            "output_path": str(output_path),
        }
        if error:
            record["error"] = error
        log.write("\n--- component_result ---\n")
        log.write(json.dumps(record, indent=2, sort_keys=True))
        log.write("\n")

    write_json(output_path, record)
    summary = _load_component_summary(context.run_paths.component_summary_path, context.run_paths.run_id)
    summary["updated_at"] = ended_at
    components = summary.setdefault("components", {})
    if isinstance(components, dict):
        components[component_id] = record
    write_json(context.run_paths.component_summary_path, summary)
    _append_trace(
        context,
        {
            "event": "finish",
            "component_id": component_id,
            "name": spec.name,
            "stage": spec.stage,
            "timestamp": ended_at,
            "status": status,
            "duration_sec": duration,
            "output_path": str(output_path),
        },
    )

    if error:
        raise RuntimeError(f"Component {component_id} failed: {error['type']}: {error['message']}")
    return result
