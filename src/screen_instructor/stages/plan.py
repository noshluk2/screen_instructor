from __future__ import annotations

from collections import defaultdict
from typing import Any

from screen_instructor.artifacts import load_concept_requests, load_lecture_timeline, load_manifest
from screen_instructor.components import run_component
from screen_instructor.jsonio import write_json
from screen_instructor.schemas import ConceptRequest, LecturePlanSection, LectureTimelineEvent
from screen_instructor.storage import record_artifact
from screen_instructor.utils import format_timestamp

from .common import StageContext


def _requests_by_event(requests: list[ConceptRequest]) -> dict[str, list[ConceptRequest]]:
    grouped: dict[str, list[ConceptRequest]] = defaultdict(list)
    for request in requests:
        grouped[request.first_event_id].append(request)
    return grouped


def _section_title(event: LectureTimelineEvent) -> str:
    if event.title and event.title != "Observed Progress":
        return event.title
    if event.event_type == "edit_urdf_model":
        return "Explain The URDF Edit"
    if "rviz" in event.event_type:
        return "Inspect The Robot In RViz"
    if "gazebo" in event.event_type or "robot_motion" in event.event_type:
        return "Validate The Robot In Gazebo"
    if "terminal" in event.event_type or "build" in event.event_type or "launch" in event.event_type:
        return "Run And Validate The Command"
    return "Explain The Visible Step"


def _voice_style(event: LectureTimelineEvent, requests: list[ConceptRequest]) -> str:
    if any(request.priority == "high" for request in requests):
        return "slow beginner explanation before describing the screen action"
    if event.active_app in {"Terminal", "RViz2", "Gazebo"}:
        return "clear validation-focused lecture voice"
    return "clear code walkthrough voice"


def _target_duration(event: LectureTimelineEvent, requests: list[ConceptRequest]) -> float:
    base_duration = max(8.0, event.end_time - event.start_time)
    concept_extra = 10.0 * len([request for request in requests if request.insertion_policy == "pause_before_event"])
    inline_extra = 5.0 * len([request for request in requests if request.insertion_policy != "pause_before_event"])
    return round(min(90.0, base_duration + concept_extra + inline_extra), 2)


def _build_sections(timeline: list[LectureTimelineEvent], requests: list[ConceptRequest]) -> dict[str, Any]:
    grouped_requests = _requests_by_event(requests)
    sections: list[LecturePlanSection] = []
    for index, event in enumerate(timeline, start=1):
        event_requests = grouped_requests.get(event.event_id, [])
        pre_roll = [request.concept_key for request in event_requests if request.insertion_policy == "pause_before_event"]
        inline = [request.concept_key for request in event_requests if request.insertion_policy != "pause_before_event"]
        title = _section_title(event)
        concept_names = ", ".join(request.concept for request in event_requests)
        if concept_names:
            teaching_goal = f"Explain {concept_names}, then connect it to: {event.teaching_intent}"
        else:
            teaching_goal = event.teaching_intent
        video_action = "pause_then_explain" if pre_roll else "play_with_voiceover"
        sections.append(
            LecturePlanSection(
                section_id=f"plan_{index:05d}",
                start_time=event.start_time,
                end_time=event.end_time,
                title=title,
                event_ids=[event.event_id],
                pre_roll_concepts=pre_roll,
                inline_concepts=inline,
                teaching_goal=teaching_goal,
                video_action=video_action,
                voice_style=_voice_style(event, event_requests),
                target_duration_sec=_target_duration(event, event_requests),
                evidence=event.evidence[:4],
            )
        )
    return {
        "section_count": len(sections),
        "sections": [section.to_dict() for section in sections],
        "concepts_planned": sorted({request.concept_key for request in requests}),
    }


def _build_video_controls(sections: list[dict[str, Any]], requests: list[ConceptRequest]) -> dict[str, Any]:
    request_names = {request.concept_key: request.concept for request in requests}
    controls: list[dict[str, Any]] = []
    for section in sections:
        start_time = float(section["start_time"])
        end_time = float(section["end_time"])
        section_title = str(section["title"])
        controls.append(
            {
                "at": format_timestamp(start_time),
                "time_sec": start_time,
                "action": "play",
                "section_id": section["section_id"],
                "reason": f"Begin {section_title}",
            }
        )
        for concept_key in section.get("pre_roll_concepts", []):
            controls.append(
                {
                    "at": format_timestamp(start_time),
                    "time_sec": start_time,
                    "action": "pause_for_concept",
                    "section_id": section["section_id"],
                    "concept_key": concept_key,
                    "concept": request_names.get(concept_key, concept_key),
                    "reason": "Introduce concept before the old lecture uses it on screen.",
                }
            )
        controls.append(
            {
                "at": format_timestamp(end_time),
                "time_sec": end_time,
                "action": "checkpoint",
                "section_id": section["section_id"],
                "reason": "End of planned evidence window.",
            }
        )
    controls.sort(key=lambda item: (float(item["time_sec"]), str(item["action"])))
    return {"video_control_count": len(controls), "video_control_timeline": controls}


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    timeline = load_lecture_timeline(context.run_paths.lecture_timeline_path)
    requests = load_concept_requests(context.run_paths.concept_requests_path)

    section_payload = run_component(
        context,
        "11_lecture_planner",
        {
            "lecture_timeline_path": str(context.run_paths.lecture_timeline_path),
            "concept_requests_path": str(context.run_paths.concept_requests_path),
        },
        lambda: _build_sections(timeline, requests),
    )
    control_payload = run_component(
        context,
        "12_video_controller",
        {"section_count": section_payload["section_count"]},
        lambda: _build_video_controls(section_payload["sections"], requests),
    )

    plan = {
        "run_id": manifest.run_id,
        "audience": "beginner",
        "goal": "Generate a clearer lecture from an old recording by inserting missing concept explanations before voice generation.",
        "sections": section_payload["sections"],
        "video_control_timeline": control_payload["video_control_timeline"],
        "voice_profile": {
            "style": "clear, patient, first-person instructor narration",
            "pace": "moderate",
            "pronunciation_policy": "expand robotics acronyms before TTS where useful",
        },
        "quality_gates": [
            "Every requested concept appears in a planned section.",
            "High-priority concepts pause before the triggering visual action.",
            "Voice chunks should stay short enough for section-by-section regeneration.",
        ],
    }
    write_json(context.run_paths.lecture_plan_path, plan)
    record_artifact(context.database_path, manifest.run_id, "lecture_plan", context.run_paths.lecture_plan_path)
    return {
        "section_count": section_payload["section_count"],
        "video_control_count": control_payload["video_control_count"],
        "lecture_plan_path": str(context.run_paths.lecture_plan_path),
    }
