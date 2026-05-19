from __future__ import annotations

from collections import Counter
from typing import Any

from screen_instructor.artifacts import load_lecture_timeline, load_manifest
from screen_instructor.components import run_component
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import ConceptRequest, LectureTimelineEvent
from screen_instructor.storage import record_artifact

from .common import StageContext


CONCEPT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "key": "ros2_workspace",
        "name": "ROS 2 workspace and packages",
        "patterns": ("colcon", "package.xml", "cmakelists", "ros2 workspace", "src/"),
        "goal": "Explain how a ROS 2 workspace organizes packages and why building it validates the lesson code.",
        "prerequisites": [],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "urdf_robot_model",
        "name": "URDF robot model",
        "patterns": ("urdf", "<robot", ".urdf", "robot description"),
        "goal": "Explain that URDF is the XML robot description used by ROS tools and simulators.",
        "prerequisites": [],
        "priority": "high",
        "policy": "pause_before_event",
    },
    {
        "key": "links_rigid_bodies",
        "name": "Links as rigid bodies",
        "patterns": ("<link", "base_link", "link name", "rigid body"),
        "goal": "Explain that links are the rigid parts of the robot model and form the physical structure.",
        "prerequisites": ["urdf_robot_model"],
        "priority": "high",
        "policy": "pause_before_event",
    },
    {
        "key": "joints_parent_child",
        "name": "Joints connect parent and child links",
        "patterns": ("<joint", "joint name", "parent link", "child link", "continuous", "revolute"),
        "goal": "Explain that joints define how one link attaches to another and what motion is allowed.",
        "prerequisites": ["links_rigid_bodies"],
        "priority": "high",
        "policy": "pause_before_event",
    },
    {
        "key": "coordinate_frames_origin",
        "name": "Coordinate frames and origin xyz/rpy",
        "patterns": ("origin xyz", "rpy", "coordinate frame", "tf", "transform", "xyz=", "rpy="),
        "goal": "Explain how xyz and rpy place robot parts in 3D space relative to a parent frame.",
        "prerequisites": ["links_rigid_bodies"],
        "priority": "high",
        "policy": "pause_before_event",
    },
    {
        "key": "inertial_properties",
        "name": "Mass and inertia for simulation",
        "patterns": ("<inertial", "mass value", "inertia", "ixx", "iyy", "izz"),
        "goal": "Explain why mass and inertia are needed when the model is simulated physically.",
        "prerequisites": ["links_rigid_bodies"],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "visual_collision_geometry",
        "name": "Visual geometry versus collision geometry",
        "patterns": ("<visual", "<collision", "geometry", "box", "cylinder", "mesh", "rgba", "material"),
        "goal": "Explain the difference between what the robot looks like and what the simulator uses for contacts.",
        "prerequisites": ["links_rigid_bodies"],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "joint_limits",
        "name": "Joint limits, effort, and velocity",
        "patterns": ("<limit", "effort", "velocity", "lower=", "upper=", "joint limit"),
        "goal": "Explain how limits keep joint motion realistic and bounded during simulation.",
        "prerequisites": ["joints_parent_child"],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "rviz_visualization",
        "name": "RViz visualization",
        "patterns": ("rviz", "visualize", "fixed frame", "display", "robotmodel"),
        "goal": "Explain that RViz visualizes ROS state so the learner can inspect frames, topics, paths, and robot models.",
        "prerequisites": [],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "gazebo_simulation",
        "name": "Gazebo simulation",
        "patterns": ("gazebo", "simulation", "simulator", "physics"),
        "goal": "Explain that Gazebo tests how the robot behaves in a physics simulation rather than only as a static model.",
        "prerequisites": [],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "ros_graph_runtime",
        "name": "ROS graph: nodes, topics, services, and actions",
        "patterns": ("ros2 topic", "ros2 node", "ros2 service", "ros2 action", "topic list", "nodes", "topics"),
        "goal": "Explain how ROS programs communicate through nodes, topics, services, and actions.",
        "prerequisites": ["ros2_workspace"],
        "priority": "medium",
        "policy": "inline_before_action",
    },
    {
        "key": "heuristic_planning",
        "name": "Heuristic planning",
        "patterns": ("heuristic", "a*", "astar", "cost", "open set", "planner"),
        "goal": "Explain how a heuristic estimates remaining cost so a planner can rank candidate paths.",
        "prerequisites": [],
        "priority": "medium",
        "policy": "inline_before_action",
    },
)


def _event_text(event: LectureTimelineEvent) -> str:
    parts = [event.title, event.visual_summary, event.teaching_intent, event.active_app]
    parts.extend(event.ocr_text)
    for item in event.terminal_context:
        parts.append(str(item.get("command", "")))
        parts.append(str(item.get("output_excerpt", "")))
    for item in event.code_context:
        parts.append(str(item.get("relative_path", "")))
        parts.append(str(item.get("excerpt", "")))
    for values in event.ros_context.values():
        parts.extend(values)
    return "\n".join(part for part in parts if part).lower()


def _first_trigger(text: str, patterns: tuple[str, ...]) -> str:
    for pattern in patterns:
        if pattern.lower() in text:
            return pattern
    return "visible lecture evidence"


def _detect_requests(context: StageContext) -> dict[str, Any]:
    manifest = load_manifest(context.run_paths.manifest_path)
    timeline = load_lecture_timeline(context.run_paths.lecture_timeline_path)
    explained: set[str] = set()
    requests: list[ConceptRequest] = []

    for event in timeline:
        text = _event_text(event)
        for concept in CONCEPT_CATALOG:
            key = str(concept["key"])
            patterns = tuple(str(item) for item in concept["patterns"])
            if key in explained:
                continue
            if not any(pattern.lower() in text for pattern in patterns):
                continue
            missing_prerequisites = [item for item in concept["prerequisites"] if item not in explained]
            priority = str(concept["priority"])
            if missing_prerequisites and priority == "medium":
                priority = "high"
            request = ConceptRequest(
                request_id=f"concept_{len(requests) + 1:05d}",
                concept_key=key,
                concept=str(concept["name"]),
                first_event_id=event.event_id,
                start_time=event.start_time,
                end_time=event.end_time,
                trigger_text=_first_trigger(text, patterns),
                explanation_goal=str(concept["goal"]),
                priority=priority,
                insertion_policy=str(concept["policy"]),
                prerequisites=list(missing_prerequisites),
                evidence=event.evidence[:4],
            )
            requests.append(request)
            explained.add(key)

    write_jsonl(context.run_paths.concept_requests_path, [request.to_dict() for request in requests])
    record_artifact(context.database_path, manifest.run_id, "concept_requests", context.run_paths.concept_requests_path)
    priorities = Counter(request.priority for request in requests)
    return {
        "concept_request_count": len(requests),
        "priority_counts": dict(sorted(priorities.items())),
        "concept_requests_path": str(context.run_paths.concept_requests_path),
        "concepts": [request.concept_key for request in requests],
    }


def run(context: StageContext) -> dict[str, object]:
    return run_component(
        context,
        "10_concept_detector",
        {
            "lecture_timeline_path": str(context.run_paths.lecture_timeline_path),
            "audience": "beginner",
        },
        lambda: _detect_requests(context),
    )
