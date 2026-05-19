from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import time

from screen_instructor.artifacts import load_changes, load_frames, load_labels, load_manifest, load_ocr_blocks
from screen_instructor.jsonio import write_jsonl
from screen_instructor.llm import OllamaClient
from screen_instructor.schemas import EventRecord
from screen_instructor.storage import record_artifact, record_events

from .common import StageContext


def _summarize_terminal(text: str) -> tuple[str, str]:
    lowered = text.lower()
    if "colcon build" in lowered or "cmake" in lowered:
        return "build_command", "Ran build command"
    if "rviz" in lowered:
        return "launch_rviz", "Opened RViz"
    if "gazebo" in lowered:
        return "launch_gazebo", "Opened Gazebo"
    if "error" in lowered or "traceback" in lowered:
        return "build_error", "Observed terminal error"
    return "terminal_activity", "Updated terminal output"


def _summarize_code(text: str) -> tuple[str, str]:
    lowered = text.lower()
    if "<robot" in lowered or ".urdf" in lowered or "xacro" in lowered:
        return "edit_urdf_model", "Edited URDF robot model"
    if "<link" in lowered or "<joint" in lowered or "<visual" in lowered or "<collision" in lowered:
        return "edit_urdf_model", "Edited URDF robot model"
    if "heuristic" in lowered:
        return "implement_heuristic", "Added heuristic logic"
    if "priority_queue" in lowered or "open set" in lowered:
        return "update_open_set", "Updated frontier data structure"
    if "#include" in lowered or "class " in lowered or "def " in lowered:
        return "algorithm_implementation", "Updated source code"
    return "code_edit", "Edited code"


def _summarize_visual(screen_type: str, text: str) -> tuple[str, str]:
    lowered = text.lower()
    if screen_type == "rviz":
        if "path" in lowered or "marker" in lowered:
            return "path_visible_in_rviz", "Observed path markers in RViz"
        return "rviz_update", "Updated RViz visualization"
    if screen_type == "gazebo":
        if "model" in lowered or "joint" in lowered:
            return "gazebo_simulation", "Observed Gazebo simulation update"
        return "robot_motion_detected", "Observed Gazebo motion update"
    return "visualization_update", "Updated visualization"


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    changes = load_changes(context.run_paths.changes_path)
    frames = {frame.frame_id: frame for frame in load_frames(context.run_paths.frame_manifest_path)}
    labels = {label.frame_id: label for label in load_labels(context.run_paths.labels_path)}
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    ocr_by_frame: dict[str, list[str]] = defaultdict(list)
    for block in ocr_blocks:
        if block.text:
            ocr_by_frame[block.frame_id].append(block.text)

    generation_config = context.config["generation"]
    model_config = context.config["models"]
    client = OllamaClient(model_config["ollama_host"], model_config["vision_model"])
    vlm_enabled = bool(generation_config["enable_vlm_enrichment"]) and client.available()
    enrichment_limit = int(generation_config["event_enrichment_limit"])

    events: list[EventRecord] = []
    vlm_observations: list[dict[str, object]] = []
    prior_event_ids: list[str] = []
    for index, change in enumerate(changes, start=1):
        label = labels.get(change.to_frame)
        screen_type = label.screen_type if label else "unknown"
        visible_text = "\n".join(ocr_by_frame.get(change.to_frame, []))
        if change.change_type == "terminal_output_update":
            event_type, title = _summarize_terminal(visible_text)
        elif change.change_type == "code_edit":
            event_type, title = _summarize_code(visible_text)
        elif change.change_type == "visualization_update":
            event_type, title = _summarize_visual(screen_type, visible_text)
        elif change.change_type == "screen_type_switch":
            event_type, title = "screen_transition", "Changed active screen"
        else:
            event_type, title = "observed_change", "Observed visible change"
            if screen_type == "unknown":
                event_type, title = "uncertain_visual_change", "Observed uncertain screen change"

        evidence = [change.summary]
        if visible_text:
            evidence.append(visible_text[:240])
        summary = f"{title}. {change.summary}."

        if vlm_enabled and index <= enrichment_limit:
            frame = frames[change.to_frame]
            prompt = context.config["prompts"]["frame_analysis"]
            started = time.perf_counter()
            enrichment = client.generate(prompt=prompt, images=[Path(frame.path)])
            latency = round(time.perf_counter() - started, 3)
            vlm_observations.append(
                {
                    "observation_id": f"vlm_{index:05d}",
                    "event_index": index,
                    "change_id": change.change_id,
                    "frame_id": frame.frame_id,
                    "timestamp": frame.timestamp,
                    "image_path": frame.path,
                    "model": model_config["vision_model"],
                    "prompt": prompt,
                    "response": enrichment or "",
                    "latency_sec": latency,
                    "status": "pass" if enrichment else "empty_response",
                }
            )
            if enrichment:
                summary = f"{summary} VLM note: {enrichment.strip()}"

        linked_prior = prior_event_ids[-2:]
        event = EventRecord(
            event_id=f"evt_{index:05d}",
            t_start=change.timestamp_start,
            t_end=change.timestamp_end,
            screen_type=screen_type,
            event_type=event_type,
            title=title,
            summary=summary,
            evidence=evidence,
            confidence=change.confidence,
            linked_prior_events=linked_prior,
        )
        events.append(event)
        prior_event_ids.append(event.event_id)

    if not events and frames:
        first_frame = min(frames.values(), key=lambda item: item.timestamp)
        events.append(
            EventRecord(
                event_id="evt_00001",
                t_start=first_frame.timestamp,
                t_end=first_frame.timestamp,
                screen_type="unknown",
                event_type="initial_observation",
                title="Observed initial frame",
                summary="The pipeline captured an initial frame but did not infer richer semantic events yet.",
                evidence=["fallback event"],
                confidence=0.4,
            )
        )

    write_jsonl(context.run_paths.events_path, [event.to_dict() for event in events])
    write_jsonl(context.run_paths.vlm_observations_path, vlm_observations)
    record_events(context.database_path, manifest.run_id, events)
    record_artifact(context.database_path, manifest.run_id, "events", context.run_paths.events_path)
    record_artifact(context.database_path, manifest.run_id, "vlm_observations", context.run_paths.vlm_observations_path)
    return {"event_count": len(events), "vlm_observation_count": len(vlm_observations), "vlm_enabled": vlm_enabled}
