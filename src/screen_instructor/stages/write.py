from __future__ import annotations

from collections import defaultdict

from screen_instructor.artifacts import load_context_graph, load_events, load_manifest
from screen_instructor.jsonio import write_json
from screen_instructor.llm import OllamaClient
from screen_instructor.storage import record_artifact
from screen_instructor.utils import format_timestamp

from .common import StageContext


def _chapter_title(event_type: str) -> str:
    mapping = {
        "algorithm_implementation": "Implementation",
        "implement_heuristic": "Heuristic Logic",
        "build_command": "Build And Run",
        "launch_rviz": "RViz Validation",
        "path_visible_in_rviz": "Path Visualization",
        "launch_gazebo": "Gazebo Validation",
        "gazebo_simulation": "Gazebo Simulation",
        "robot_motion_detected": "Robot Motion",
    }
    return mapping.get(event_type, "Observed Progress")


def _conceptual_sentence(event_type: str, title: str) -> str:
    if event_type == "implement_heuristic":
        return f"{title}. This likely introduces the score estimate that helps rank candidate nodes during planning."
    if event_type == "launch_rviz":
        return f"{title}. RViz is the visualization layer used to inspect whether the planner is producing visible path output."
    if event_type == "launch_gazebo":
        return f"{title}. Gazebo is the simulator used to test whether the robot behavior matches the code changes."
    if event_type in {"path_visible_in_rviz", "rviz_update"}:
        return f"{title}. This is a validation step that connects earlier code work to visual feedback."
    if event_type in {"gazebo_simulation", "robot_motion_detected"}:
        return f"{title}. This suggests the tutorial is checking behavior in simulation rather than only checking static output."
    if event_type == "build_command":
        return f"{title}. This moves the workflow from implementation into execution and verification."
    return f"{title}. This segment advances the tutorial and contributes to the overall workflow."


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    events = load_events(context.run_paths.events_path)
    graph = load_context_graph(context.run_paths.graph_path)
    grouped: dict[str, list] = defaultdict(list)
    for event in events:
        grouped[_chapter_title(event.event_type)].append(event)

    chapter_lines = ["# Chapter Summary", ""]
    objective_lines = ["# Objective Timeline", ""]
    conceptual_lines = ["# Conceptual Timeline", ""]
    final_lines = [
        "# Final Teaching Transcript",
        "",
        f"This transcript was generated from visible screen evidence for run `{manifest.run_id}`.",
        "",
    ]

    rviz_explained = False
    gazebo_explained = False

    for chapter_index, (chapter_title, chapter_events) in enumerate(grouped.items(), start=1):
        chapter_lines.append(f"## Chapter {chapter_index}: {chapter_title}")
        for event in chapter_events:
            chapter_lines.append(f"- {format_timestamp(event.t_start)} {event.title}")
        chapter_lines.append("")

    for event in events:
        timestamp = format_timestamp(event.t_start)
        evidence = "; ".join(event.evidence[:2])
        objective_lines.append(f"- `{timestamp}` {event.title}: {evidence}")
        conceptual_lines.append(f"## {timestamp} - {event.title}")
        conceptual_lines.append(_conceptual_sentence(event.event_type, event.title))
        conceptual_lines.append("")

    for chapter_index, (chapter_title, chapter_events) in enumerate(grouped.items(), start=1):
        final_lines.append(f"## Chapter {chapter_index}: {chapter_title}")
        final_lines.append("")
        for event in chapter_events:
            paragraph = _conceptual_sentence(event.event_type, event.title)
            if event.event_type == "launch_rviz" and not rviz_explained:
                paragraph += " RViz is a robotics visualization tool, so this is the moment where the tutorial begins checking whether the planner output is visible on screen."
                rviz_explained = True
            if event.event_type == "launch_gazebo" and not gazebo_explained:
                paragraph += " Gazebo is a simulator, so this step tests whether the robot's behavior follows from the planner logic instead of only producing a static path."
                gazebo_explained = True
            final_lines.append(paragraph)
            if event.summary:
                final_lines.append(f"Grounding note: {event.summary}")
            final_lines.append("")

    generation_config = context.config["generation"]
    if generation_config["enable_text_rewrite"]:
        client = OllamaClient(context.config["models"]["ollama_host"], context.config["models"]["text_model"])
        if client.available():
            rewritten = client.generate(
                prompt=context.config["prompts"]["text_rewrite"] + "\n\n" + "\n".join(final_lines)
            )
            if rewritten:
                final_lines = ["# Final Teaching Transcript", "", rewritten.strip(), ""]

    context.run_paths.chapter_summary_path.write_text("\n".join(chapter_lines), encoding="utf-8")
    context.run_paths.objective_path.write_text("\n".join(objective_lines), encoding="utf-8")
    context.run_paths.conceptual_path.write_text("\n".join(conceptual_lines), encoding="utf-8")
    context.run_paths.final_transcript_path.write_text("\n".join(final_lines), encoding="utf-8")
    write_json(
        context.run_paths.reports_dir / "graph_state_snapshot.json",
        graph.state,
    )
    for kind, artifact in (
        ("chapter_summary", context.run_paths.chapter_summary_path),
        ("objective_timeline", context.run_paths.objective_path),
        ("conceptual_timeline", context.run_paths.conceptual_path),
        ("final_teaching_transcript", context.run_paths.final_transcript_path),
    ):
        record_artifact(context.database_path, manifest.run_id, kind, artifact)
    return {"chapter_count": len(grouped), "event_count": len(events)}
