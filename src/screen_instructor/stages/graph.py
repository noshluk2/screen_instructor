from __future__ import annotations

from screen_instructor.artifacts import load_events, load_manifest
from screen_instructor.jsonio import write_json
from screen_instructor.schemas import ContextGraph
from screen_instructor.storage import record_artifact

from .common import StageContext, find_filename_hint


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    events = load_events(context.run_paths.events_path)

    nodes: list[dict[str, object]] = []
    edges: list[dict[str, object]] = []
    state = {
        "current_algorithm": "unknown",
        "current_stage": "ingest",
        "active_file": None,
        "latest_run_status": "unknown",
        "linked_visualization": None,
        "seen_tools": [],
    }

    last_code_event: str | None = None
    last_event_id: str | None = None
    for event in events:
        nodes.append(
            {
                "id": event.event_id,
                "event_type": event.event_type,
                "title": event.title,
                "t_start": event.t_start,
                "t_end": event.t_end,
                "screen_type": event.screen_type,
            }
        )
        if last_event_id:
            edges.append({"source": last_event_id, "target": event.event_id, "type": "temporal_order"})
        last_event_id = event.event_id

        joined_evidence = " ".join(event.evidence)
        filename_hint = find_filename_hint(joined_evidence)
        if filename_hint:
            state["active_file"] = filename_hint

        if event.event_type in {"algorithm_implementation", "implement_heuristic", "update_open_set", "code_edit"}:
            state["current_stage"] = "algorithm_implementation"
            state["current_algorithm"] = "A*" if "heuristic" in joined_evidence.lower() or "a*" in joined_evidence.lower() else state["current_algorithm"]
            last_code_event = event.event_id
        elif event.event_type in {"build_command", "launch_rviz", "launch_gazebo", "terminal_activity"}:
            state["current_stage"] = "execution"
        elif event.event_type in {"build_error"}:
            state["current_stage"] = "correction"
            state["latest_run_status"] = "error"
        elif event.event_type in {"path_visible_in_rviz", "rviz_update"}:
            state["current_stage"] = "visual_validation"
            state["linked_visualization"] = "rviz"
        elif event.event_type in {"gazebo_simulation", "robot_motion_detected"}:
            state["current_stage"] = "simulation_validation"
            state["linked_visualization"] = "gazebo"

        if "success" in joined_evidence.lower():
            state["latest_run_status"] = "success"

        if event.screen_type not in state["seen_tools"]:
            state["seen_tools"].append(event.screen_type)

        if last_code_event and event.event_type in {"launch_rviz", "path_visible_in_rviz", "launch_gazebo", "gazebo_simulation", "robot_motion_detected"} and last_code_event != event.event_id:
            edges.append({"source": last_code_event, "target": event.event_id, "type": "validation"})

    graph = ContextGraph(run_id=manifest.run_id, nodes=nodes, edges=edges, state=state)
    write_json(context.run_paths.graph_path, graph.to_dict())
    record_artifact(context.database_path, manifest.run_id, "context_graph", context.run_paths.graph_path)
    return {"node_count": len(nodes), "edge_count": len(edges)}
