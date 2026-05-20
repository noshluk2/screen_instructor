from __future__ import annotations

import html
import re
import struct
import zlib
from pathlib import Path

from screen_instructor.artifacts import load_concept_requests, load_frames, load_lecture_plan, load_lecture_timeline, load_manifest
from screen_instructor.components import run_component
from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.llm import OllamaClient
from screen_instructor.schemas import ConceptRequest, FrameSample, LectureEditBlock, LectureSegment, LectureTimelineEvent, ScriptChunk, TeachingNote
from screen_instructor.storage import record_artifact
from screen_instructor.utils import format_timestamp

from .common import StageContext


WORDS_PER_SECOND = 2.35
GROUP_MAX_SECONDS = 75.0


def _segment_title(event_type: str) -> str:
    if event_type == "edit_urdf_model":
        return "URDF Robot Model"
    if "rviz" in event_type:
        return "RViz Visualization"
    if "gazebo" in event_type or "robot_motion" in event_type:
        return "Gazebo Simulation"
    if "build" in event_type or "terminal" in event_type or "launch" in event_type:
        return "Run And Verify"
    if "code" in event_type or "implementation" in event_type or "heuristic" in event_type:
        return "Code Implementation"
    if "error" in event_type:
        return "Troubleshooting"
    return "Observed Progress"


def _combined_text(events: list[LectureTimelineEvent]) -> str:
    parts: list[str] = []
    for event in events:
        parts.append(event.title)
        parts.append(event.visual_summary)
        parts.extend(event.ocr_text)
        for item in event.code_context:
            parts.append(str(item.get("excerpt", "")))
        for item in event.terminal_context:
            parts.append(str(item.get("command", "")))
            parts.append(str(item.get("output_excerpt", "")))
    return "\n".join(part for part in parts if part).lower()


def _group_timeline(timeline: list[LectureTimelineEvent]) -> list[list[LectureTimelineEvent]]:
    groups: list[list[LectureTimelineEvent]] = []
    current: list[LectureTimelineEvent] = []
    current_title = ""

    for event in timeline:
        event_title = _segment_title(event.event_type)
        if not current:
            current = [event]
            current_title = event_title
            continue
        duration = max(event.end_time, event.start_time) - current[0].start_time
        should_split = event_title != current_title or duration > GROUP_MAX_SECONDS
        if should_split:
            groups.append(current)
            current = [event]
            current_title = event_title
        else:
            current.append(event)
    if current:
        groups.append(current)

    merged: list[list[LectureTimelineEvent]] = []
    for group in groups:
        duration = group[-1].end_time - group[0].start_time
        if merged and duration < 12:
            merged[-1].extend(group)
        else:
            merged.append(group)
    return merged


def _group_title(events: list[LectureTimelineEvent]) -> str:
    text = _combined_text(events)
    has_urdf = "urdf" in text or "<robot" in text or "<link" in text or "<joint" in text
    if "ros: preview urdf" in text:
        return "Preview The URDF From VS Code"
    if "limit" in text or "effort" in text or "velocity" in text:
        return "Configure Joint Limits"
    if "continuous" in text or "revolute" in text or "<joint" in text or "joint name" in text:
        return "Connect Links With Joints"
    if has_urdf and ("material" in text or "rgba" in text):
        return "Add Visual Materials"
    if "collision" in text:
        return "Add Collision Geometry"
    if "cylinder" in text or "box" in text or "geometry" in text:
        return "Define Link Geometry"
    if "inertial" in text or "inertia" in text or "mass value" in text:
        return "Add Inertial Properties"
    if "base_link" in text or "base link" in text:
        return "Create The Base Link"
    if "<link" in text or "world" in text:
        return "Create Links In The Robot Model"
    if "<robot" in text or ".urdf" in text or "big_bazu.urdf" in text or "urdf" in text:
        return "Create The URDF Skeleton"
    if "visual studio code" in text or "explorer" in text or "command palette" in text:
        return "Navigate The ROS Package"
    return _segment_title(events[0].event_type)


def _technical_context(events: list[LectureTimelineEvent]) -> str:
    text = _combined_text(events)
    concepts: list[str] = []
    if "<robot" in text or ".urdf" in text or "big_bazu.urdf" in text or "urdf" in text:
        concepts.append("the URDF file is the XML description of the robot")
    if "world" in text:
        concepts.append("the world link gives the model a fixed reference")
    if "base_link" in text or "base link" in text:
        concepts.append("base_link is the root physical link of the robot")
    if "<link" in text or "link name" in text:
        concepts.append("links represent rigid bodies")
    if "<joint" in text or "joint name" in text:
        concepts.append("joints define how links are connected")
    if "origin xyz" in text or "rpy" in text:
        concepts.append("origin xyz and rpy place each link or joint in 3D space")
    if "inertial" in text or "mass value" in text or "inertia" in text:
        concepts.append("inertial tags provide mass and inertia values for simulation")
    if "visual" in text or "collision" in text:
        concepts.append("visual and collision blocks separate what the robot looks like from what the simulator collides with")
    if "cylinder" in text or "box" in text:
        concepts.append("primitive shapes such as cylinders and boxes define simple geometry")
    if "material" in text or "rgba" in text:
        concepts.append("materials and rgba values control visible colors")
    if "limit" in text or "effort" in text or "velocity" in text:
        concepts.append("joint limits constrain range, effort, and velocity")
    if not concepts:
        return "This section is grounded in the visible screen changes and OCR text from the recording."
    return "This matters because " + "; ".join(list(dict.fromkeys(concepts))[:4]) + "."


def _student_takeaway(title: str, events: list[LectureTimelineEvent]) -> str:
    text = _combined_text(events)
    if "big_bazu.urdf" in text or ".urdf" in text or "urdf" in text:
        if title == "Create The URDF Skeleton":
            return "Create The URDF Skeleton. I start by opening `big_bazu.urdf` and setting up the root robot structure."
        if title == "Create Links In The Robot Model":
            return "Create Links In The Robot Model. I am adding the rigid bodies that will make up the robot."
        if title == "Create The Base Link":
            return "Create The Base Link. I define the base frame that the rest of the robot can attach to."
        if title == "Add Inertial Properties":
            return "Add Inertial Properties. I add mass and inertia data so the model can behave correctly in simulation."
        if title == "Define Link Geometry":
            return "Define Link Geometry. I describe the physical shapes that make each robot part visible and simulatable."
        if title == "Add Collision Geometry":
            return "Add Collision Geometry. I add the geometry the simulator will use for contact and collision checks."
        if title == "Add Visual Materials":
            return "Add Visual Materials. I assign visual geometry and colors so the robot model is easier to inspect."
        if title == "Connect Links With Joints":
            return "Connect Links With Joints. I define how each link is attached and how it is allowed to move."
        if title == "Configure Joint Limits":
            return "Configure Joint Limits. I constrain the joint range, effort, and velocity so the model has realistic motion."
        if title == "Preview The URDF From VS Code":
            return "Preview The URDF From VS Code. I use the editor tooling to check whether the robot description is taking shape."
        return f"{title}. I am building the robot description inside `big_bazu.urdf`, step by step."
    if "visual studio code" in text or "explorer" in text:
        return f"{title}. Here I am navigating the ROS package and opening the files needed for the robot description."
    return f"{title}. This section advances the lesson based on the visible changes in the recording."


def _visible_evidence(events: list[LectureTimelineEvent]) -> str:
    snippets: list[str] = []
    for event in events:
        for text in event.ocr_text:
            cleaned = " ".join(text.split())
            if cleaned and cleaned.lower() not in {"sampled frame changed", "gazebo frame changed"}:
                snippets.append(cleaned[:180])
    unique = list(dict.fromkeys(snippets))
    return " | ".join(unique[:4]) if unique else events[0].visual_summary



def _concepts_for_events(requests: list[ConceptRequest], event_ids: list[str]) -> list[ConceptRequest]:
    event_id_set = set(event_ids)
    return [request for request in requests if request.first_event_id in event_id_set]


def _plan_sections_by_event(lecture_plan: dict[str, object]) -> dict[str, dict[str, object]]:
    sections = lecture_plan.get("sections", []) if lecture_plan else []
    mapped: dict[str, dict[str, object]] = {}
    if not isinstance(sections, list):
        return mapped
    for section in sections:
        if not isinstance(section, dict):
            continue
        for event_id in section.get("event_ids", []):
            mapped[str(event_id)] = section
    return mapped


def _voice_style_for_group(lecture_plan: dict[str, object], event_ids: list[str]) -> str:
    by_event = _plan_sections_by_event(lecture_plan)
    styles = [str(by_event[event_id].get("voice_style", "")) for event_id in event_ids if event_id in by_event]
    return next((style for style in styles if style), "clear lecture voice")


def _concept_explanation_text(request: ConceptRequest) -> str:
    concept = request.concept
    if request.concept_key == "urdf_robot_model":
        return "Before I continue, URDF means Unified Robot Description Format. In this lesson it is the structured XML file that tells ROS what parts the robot has and how those parts relate to each other."
    if request.concept_key == "links_rigid_bodies":
        return "A link is one rigid body in the robot. When I add a link such as base link, I am naming a physical part that later joints, visuals, collisions, and inertial values can attach to."
    if request.concept_key == "joints_parent_child":
        return "A joint connects a parent link to a child link. The joint type decides whether that connection is fixed, rotates, slides, or moves continuously."
    if request.concept_key == "coordinate_frames_origin":
        return "The origin values place one part relative to another. The x y z numbers move it in space, and roll pitch yaw rotates the frame so the geometry lines up correctly."
    if request.concept_key == "inertial_properties":
        return "Inertial properties tell the simulator the mass and resistance to rotation for a part. Without them, a robot can look correct but behave poorly in physics."
    if request.concept_key == "visual_collision_geometry":
        return "Visual geometry is what we see, while collision geometry is what the simulator uses for contact. They can match, but they are separate because simple collision shapes often simulate more reliably."
    if request.concept_key == "joint_limits":
        return "Joint limits put bounds on motion, effort, and speed. They keep the simulated robot from moving in ways the real mechanism should not allow."
    if request.concept_key == "rviz_visualization":
        return "RViz is the inspection tool. It lets me see frames, robot models, topics, and planned paths so I can verify what ROS is publishing."
    if request.concept_key == "gazebo_simulation":
        return "Gazebo is the physics simulator. It checks behavior over time, so it is useful after the model or code looks correct statically."
    if request.concept_key == "ros_graph_runtime":
        return "At runtime, ROS programs communicate through the ROS graph. Nodes do the work, topics stream data, services handle request-response calls, and actions represent longer goals."
    if request.concept_key == "ros2_workspace":
        return "A ROS two workspace groups packages that are built together. Building the workspace is the point where source files become runnable packages and errors become visible."
    if request.concept_key == "heuristic_planning":
        return "A heuristic is an estimate of remaining cost. In a planner, it helps rank which candidate path should be explored first."
    return f"Before using {concept}, I need to explain it in simple terms. {request.explanation_goal}"


def _build_concept_explanations(requests: list[ConceptRequest]) -> dict[str, object]:
    explanations = {
        request.concept_key: {
            "request_id": request.request_id,
            "concept": request.concept,
            "priority": request.priority,
            "insertion_policy": request.insertion_policy,
            "text": _concept_explanation_text(request),
        }
        for request in requests
    }
    return {
        "concept_explanation_count": len(explanations),
        "explanations": explanations,
    }


VISUAL_TEMPLATES: dict[str, dict[str, object]] = {
    "urdf_robot_model": {
        "title": "URDF Robot Model",
        "subtitle": "A robot description is a tree of links connected by joints.",
        "diagram": "robot",
        "bullets": ["Robot = named model", "Links = rigid parts", "Joints = relationships"],
    },
    "links_rigid_bodies": {
        "title": "URDF Link",
        "subtitle": "A link represents one rigid physical part of the robot.",
        "diagram": "link",
        "bullets": ["Named rigid body", "Can hold visual geometry", "Can hold collision and inertial data"],
    },
    "joints_parent_child": {
        "title": "URDF Joint",
        "subtitle": "A joint connects a parent link to a child link.",
        "diagram": "joint",
        "bullets": ["Parent = existing reference link", "Child = attached link", "Type controls fixed or moving behavior"],
    },
    "coordinate_frames_origin": {
        "title": "Origin xyz/rpy",
        "subtitle": "Origins place child frames relative to parent frames.",
        "diagram": "frame",
        "bullets": ["xyz moves the frame", "rpy rotates the frame", "Small offsets change where geometry appears"],
    },
    "visual_collision_geometry": {
        "title": "Visual vs Collision",
        "subtitle": "The visible shape and physics contact shape can be different.",
        "diagram": "visual_collision",
        "bullets": ["Visual = what you inspect", "Collision = what the simulator touches", "Simple collision shapes are usually more stable"],
    },
    "inertial_properties": {
        "title": "Inertial Properties",
        "subtitle": "Mass and inertia tell the simulator how a link behaves physically.",
        "diagram": "inertia",
        "bullets": ["Mass affects forces", "Inertia affects rotation", "Bad values make simulation unstable"],
    },
    "joint_limits": {
        "title": "Joint Limits",
        "subtitle": "Limits keep a moving joint inside realistic bounds.",
        "diagram": "limits",
        "bullets": ["Lower and upper bound the range", "Effort caps force or torque", "Velocity caps speed"],
    },
}


def _run_relative(context: StageContext, path: Path) -> str:
    try:
        return str(path.relative_to(context.run_paths.run_dir))
    except ValueError:
        return str(path)


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "concept"


def _nearest_frame(frames: list[FrameSample], timestamp: float) -> FrameSample | None:
    if not frames:
        return None
    return min(frames, key=lambda frame: abs(frame.timestamp - timestamp))


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _write_plain_png(path: Path, width: int = 1280, height: int = 720, rgb: tuple[int, int, int] = (247, 250, 252)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = bytes(rgb) * width
    raw = b"".join(b"\x00" + row for _ in range(height))
    payload = b"\x89PNG\r\n\x1a\n"
    payload += _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    payload += _png_chunk(b"IDAT", zlib.compress(raw, 9))
    payload += _png_chunk(b"IEND", b"")
    path.write_bytes(payload)


def _draw_preview_png(path: Path, template: dict[str, object]) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (1280, 720), (247, 250, 252))
        draw = ImageDraw.Draw(image)
        try:
            title_font = ImageFont.truetype("DejaVuSans-Bold.ttf", 54)
            body_font = ImageFont.truetype("DejaVuSans.ttf", 32)
            small_font = ImageFont.truetype("DejaVuSans.ttf", 26)
        except Exception:
            title_font = body_font = small_font = ImageFont.load_default()
        draw.rectangle((0, 0, 1280, 720), fill=(247, 250, 252))
        draw.rectangle((0, 0, 1280, 96), fill=(22, 101, 120))
        draw.text((56, 24), str(template["title"]), fill=(255, 255, 255), font=title_font)
        draw.text((56, 128), str(template["subtitle"]), fill=(31, 41, 55), font=body_font)
        draw.rectangle((88, 250, 520, 500), fill=(219, 234, 254), outline=(37, 99, 235), width=5)
        draw.rectangle((700, 250, 1120, 500), fill=(220, 252, 231), outline=(22, 163, 74), width=5)
        draw.line((520, 375, 700, 375), fill=(55, 65, 81), width=8)
        draw.text((185, 350), "base_link", fill=(30, 64, 175), font=small_font)
        draw.text((790, 350), "child_link", fill=(21, 128, 61), font=small_font)
        for index, bullet in enumerate(template.get("bullets", []), start=1):
            draw.text((120, 560 + (index - 1) * 42), f"{index}. {bullet}", fill=(31, 41, 55), font=small_font)
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
    except Exception:
        _write_plain_png(path)


def _svg_diagram(template: dict[str, object]) -> str:
    title = html.escape(str(template["title"]))
    subtitle = html.escape(str(template["subtitle"]))
    bullets = [html.escape(str(item)) for item in template.get("bullets", [])]
    bullet_lines = "\n".join(
        f'<text x="820" y="{318 + index * 56}" class="body">{index + 1}. {bullet}</text>'
        for index, bullet in enumerate(bullets)
    )
    diagram = str(template.get("diagram", "generic"))
    if diagram == "frame":
        visual = """
        <line x1="295" y1="430" x2="295" y2="250" class="axis-y"/>
        <line x1="295" y1="430" x2="500" y2="430" class="axis-x"/>
        <line x1="295" y1="430" x2="185" y2="545" class="axis-z"/>
        <text x="510" y="438" class="label">x</text>
        <text x="285" y="240" class="label">z</text>
        <text x="150" y="572" class="label">y</text>
        <rect x="360" y="285" width="220" height="120" rx="14" class="part-a"/>
        <text x="396" y="354" class="shape-label">child frame</text>
        """
    elif diagram == "visual_collision":
        visual = """
        <rect x="135" y="285" width="270" height="160" rx="20" class="part-a"/>
        <rect x="445" y="305" width="270" height="120" rx="10" class="part-b"/>
        <text x="205" y="374" class="shape-label">visual</text>
        <text x="505" y="374" class="shape-label">collision</text>
        """
    elif diagram == "limits":
        visual = """
        <path d="M170 430 A210 210 0 0 1 590 430" class="arc"/>
        <line x1="380" y1="430" x2="220" y2="315" class="joint-line"/>
        <line x1="380" y1="430" x2="545" y2="320" class="joint-line muted"/>
        <circle cx="380" cy="430" r="34" class="joint-dot"/>
        <text x="155" y="482" class="label">lower</text>
        <text x="548" y="482" class="label">upper</text>
        """
    elif diagram == "inertia":
        visual = """
        <rect x="205" y="275" width="360" height="210" rx="22" class="part-a"/>
        <circle cx="385" cy="380" r="56" class="joint-dot"/>
        <text x="335" y="390" class="shape-label">mass</text>
        <path d="M250 525 C330 585 445 585 520 525" class="arc"/>
        <text x="300" y="625" class="label">rotation resistance</text>
        """
    elif diagram == "joint":
        visual = """
        <rect x="100" y="315" width="240" height="150" rx="18" class="part-a"/>
        <rect x="520" y="315" width="240" height="150" rx="18" class="part-b"/>
        <line x1="340" y1="390" x2="520" y2="390" class="joint-line"/>
        <circle cx="430" cy="390" r="28" class="joint-dot"/>
        <text x="150" y="397" class="shape-label">parent</text>
        <text x="575" y="397" class="shape-label">child</text>
        """
    elif diagram == "link":
        visual = """
        <rect x="210" y="285" width="390" height="230" rx="24" class="part-a"/>
        <text x="320" y="414" class="shape-label">rigid body</text>
        <circle cx="210" cy="400" r="18" class="joint-dot"/>
        <circle cx="600" cy="400" r="18" class="joint-dot"/>
        """
    else:
        visual = """
        <rect x="120" y="315" width="260" height="150" rx="18" class="part-a"/>
        <rect x="520" y="315" width="260" height="150" rx="18" class="part-b"/>
        <line x1="380" y1="390" x2="520" y2="390" class="joint-line"/>
        <circle cx="450" cy="390" r="26" class="joint-dot"/>
        <text x="170" y="397" class="shape-label">base_link</text>
        <text x="555" y="397" class="shape-label">wheel_link</text>
        """
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
  <style>
    .bg {{ fill: #f8fafc; }}
    .header {{ fill: #166578; }}
    .title {{ fill: white; font: 700 54px sans-serif; }}
    .subtitle {{ fill: #1f2937; font: 400 32px sans-serif; }}
    .body {{ fill: #1f2937; font: 400 30px sans-serif; }}
    .label {{ fill: #334155; font: 700 28px sans-serif; }}
    .shape-label {{ fill: #0f172a; font: 700 30px sans-serif; }}
    .part-a {{ fill: #dbeafe; stroke: #2563eb; stroke-width: 5; }}
    .part-b {{ fill: #dcfce7; stroke: #16a34a; stroke-width: 5; }}
    .joint-line {{ stroke: #374151; stroke-width: 10; stroke-linecap: round; }}
    .joint-line.muted {{ stroke: #94a3b8; }}
    .joint-dot {{ fill: #fef3c7; stroke: #d97706; stroke-width: 5; }}
    .arc {{ fill: none; stroke: #d97706; stroke-width: 9; stroke-linecap: round; }}
    .axis-x {{ stroke: #dc2626; stroke-width: 8; stroke-linecap: round; }}
    .axis-y {{ stroke: #16a34a; stroke-width: 8; stroke-linecap: round; }}
    .axis-z {{ stroke: #2563eb; stroke-width: 8; stroke-linecap: round; }}
  </style>
  <rect width="1280" height="720" class="bg"/>
  <rect width="1280" height="96" class="header"/>
  <text x="56" y="66" class="title">{title}</text>
  <text x="56" y="146" class="subtitle">{subtitle}</text>
  <rect x="64" y="220" width="720" height="420" rx="18" fill="#ffffff" stroke="#cbd5e1" stroke-width="3"/>
  {visual}
  <rect x="800" y="220" width="400" height="420" rx="18" fill="#ffffff" stroke="#cbd5e1" stroke-width="3"/>
  {bullet_lines}
</svg>
"""


def _visual_template_for(request: ConceptRequest) -> tuple[str, dict[str, object], bool]:
    template = VISUAL_TEMPLATES.get(request.concept_key)
    if template:
        return request.concept_key, template, False
    return (
        "generic_concept_card",
        {
            "title": request.concept,
            "subtitle": request.explanation_goal,
            "diagram": "generic",
            "bullets": ["Pause before continuing", "Define the idea", "Connect it back to the screen"],
        },
        True,
    )


def _write_visual_assets(context: StageContext, block_id: str, request: ConceptRequest) -> dict[str, object]:
    template_key, template, is_generic = _visual_template_for(request)
    base = f"{block_id}_{_slug(template_key)}"
    svg_path = context.run_paths.visuals_dir / f"{base}.svg"
    png_path = context.run_paths.visuals_dir / f"{base}.png"
    svg_path.write_text(_svg_diagram(template), encoding="utf-8")
    _draw_preview_png(png_path, template)
    return {
        "visual_asset_path": _run_relative(context, png_path),
        "visual_source_path": _run_relative(context, svg_path),
        "visual_template_key": template_key,
        "visual_is_generic": is_generic,
    }


def _write_block_text(context: StageContext, block_id: str, narration: str) -> tuple[str, str]:
    text_path = context.run_paths.audio_blocks_dir / f"{block_id}.txt"
    audio_path = context.run_paths.audio_blocks_dir / f"{block_id}.wav"
    text_path.write_text(narration.strip() + "\n", encoding="utf-8")
    return _run_relative(context, text_path), _run_relative(context, audio_path)


def _requests_by_key(requests: list[ConceptRequest]) -> dict[str, ConceptRequest]:
    return {request.concept_key: request for request in requests}


def _events_by_id(timeline: list[LectureTimelineEvent]) -> dict[str, LectureTimelineEvent]:
    return {event.event_id: event for event in timeline}


def _section_events(section: dict[str, object], timeline_by_id: dict[str, LectureTimelineEvent]) -> list[LectureTimelineEvent]:
    event_ids = [str(item) for item in _list_value(section.get("event_ids")) if str(item)]
    return [timeline_by_id[event_id] for event_id in event_ids if event_id in timeline_by_id]


def _concept_narration(request: ConceptRequest, explanation: str) -> str:
    return f"{explanation} Once that idea is clear, the next screen action will make more sense."


def _walkthrough_narration(section: dict[str, object], events: list[LectureTimelineEvent]) -> str:
    if section.get("title"):
        title = str(section["title"])
    elif events:
        title = _group_title(events)
    else:
        title = "Visible Step"
    goal = str(section.get("teaching_goal") or "")
    if events:
        takeaway = _student_takeaway(title, events)
        technical_context = _technical_context(events)
        visible = _visible_evidence(events)
    else:
        takeaway = f"{title}. This section advances the lesson based on the planned teaching step."
        technical_context = goal or "This step is grounded in the planned teaching timeline."
        visible = ""
    parts = [takeaway, goal if goal and "Explain " not in goal else "", technical_context]
    if visible and visible not in technical_context:
        parts.append(f"On screen, the useful evidence is: {visible}.")
    return " ".join(dict.fromkeys(part for part in parts if part)).strip()


def _sort_sections(lecture_plan: dict[str, object], timeline: list[LectureTimelineEvent]) -> list[dict[str, object]]:
    sections = lecture_plan.get("sections", []) if lecture_plan else []
    if isinstance(sections, list) and sections:
        return sorted((section for section in sections if isinstance(section, dict)), key=lambda item: float(item.get("start_time", 0.0)))
    return [
        {
            "section_id": f"plan_{index:05d}",
            "start_time": event.start_time,
            "end_time": event.end_time,
            "title": event.title,
            "event_ids": [event.event_id],
            "pre_roll_concepts": [],
            "inline_concepts": [],
            "voice_style": "clear lecture voice",
            "target_duration_sec": max(1.0, event.end_time - event.start_time),
        }
        for index, event in enumerate(timeline, start=1)
    ]


def _list_value(value: object) -> list[object]:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if value is None:
        return []
    return [value]


def _append_concept_block(
    context: StageContext,
    blocks: list[LectureEditBlock],
    chunks: list[ScriptChunk],
    segments: list[LectureSegment],
    notes: list[TeachingNote],
    request: ConceptRequest,
    explanation: str,
    frames: list[FrameSample],
    section: dict[str, object],
    event_ids: list[str],
) -> None:
    block_id = f"block_{len(blocks) + 1:05d}"
    source_time = float(section.get("start_time", request.start_time))
    narration = _concept_narration(request, explanation)
    narration_text_path, narration_audio_path = _write_block_text(context, block_id, narration)
    frame = _nearest_frame(frames, source_time)
    visual = _write_visual_assets(context, block_id, request)
    duration = _estimate_duration(narration)
    title = f"Concept: {request.concept}"
    segment = LectureSegment(
        segment_id=f"lesson_seg_{len(segments) + 1:05d}",
        start_time=source_time,
        end_time=source_time,
        title=title,
        event_ids=event_ids,
        teaching_goal=request.explanation_goal,
    )
    note = TeachingNote(
        note_id=f"note_{len(notes) + 1:05d}",
        segment_id=segment.segment_id,
        visible_evidence=request.trigger_text,
        technical_context=request.explanation_goal,
        student_takeaway=title,
        warning="",
        concept_explanations=[explanation],
        voice_guidance="slow beginner concept explanation",
    )
    block = LectureEditBlock(
        block_id=block_id,
        block_type="concept_insert",
        source_time=source_time,
        source_start=None,
        source_end=None,
        output_duration_sec=duration,
        hold_frame_id=frame.frame_id if frame else None,
        hold_frame_path=_run_relative(context, Path(frame.path)) if frame else None,
        visual_asset_path=str(visual["visual_asset_path"]),
        visual_source_path=str(visual["visual_source_path"]),
        narration_text_path=narration_text_path,
        narration_audio_path=narration_audio_path,
        resume_source_time=source_time,
        script_chunk_id=block_id,
        segment_id=segment.segment_id,
        title=title,
        concept_ids=[request.concept_key],
        event_ids=event_ids,
        voice_style=note.voice_guidance,
        source_insertion_policy=request.insertion_policy,
        visual_template_key=str(visual["visual_template_key"]),
        visual_is_generic=bool(visual["visual_is_generic"]),
    )
    chunk = ScriptChunk(
        chunk_id=block_id,
        segment_id=segment.segment_id,
        start_time=source_time,
        end_time=source_time,
        narration=narration,
        estimated_duration_sec=duration,
        target_duration_sec=duration,
        concept_ids=[request.concept_key],
        voice_style=note.voice_guidance,
        block_type="concept_insert",
        narration_text_path=narration_text_path,
        narration_audio_path=narration_audio_path,
    )
    blocks.append(block)
    chunks.append(chunk)
    segments.append(segment)
    notes.append(note)


def _append_walkthrough_block(
    context: StageContext,
    blocks: list[LectureEditBlock],
    chunks: list[ScriptChunk],
    segments: list[LectureSegment],
    notes: list[TeachingNote],
    section: dict[str, object],
    events: list[LectureTimelineEvent],
) -> None:
    start_time = float(section.get("start_time", events[0].start_time if events else 0.0))
    end_time = float(section.get("end_time", events[-1].end_time if events else start_time))
    if end_time < start_time:
        end_time = start_time
    block_id = f"block_{len(blocks) + 1:05d}"
    if section.get("title"):
        title = str(section["title"])
    elif events:
        title = _group_title(events)
    else:
        title = "Visible Step"
    event_ids = [event.event_id for event in events] or [str(item) for item in _list_value(section.get("event_ids"))]
    narration = _walkthrough_narration(section, events)
    narration_text_path, narration_audio_path = _write_block_text(context, block_id, narration)
    estimated = _estimate_duration(narration)
    target = float(section.get("target_duration_sec", max(1.0, end_time - start_time)) or max(1.0, end_time - start_time))
    segment = LectureSegment(
        segment_id=f"lesson_seg_{len(segments) + 1:05d}",
        start_time=start_time,
        end_time=end_time,
        title=title,
        event_ids=event_ids,
        teaching_goal=str(section.get("teaching_goal") or ""),
    )
    note = TeachingNote(
        note_id=f"note_{len(notes) + 1:05d}",
        segment_id=segment.segment_id,
        visible_evidence=_visible_evidence(events) if events else "",
        technical_context=_technical_context(events) if events else str(section.get("teaching_goal") or ""),
        student_takeaway=_student_takeaway(title, events) if events else title,
        warning="",
        concept_explanations=[],
        voice_guidance=str(section.get("voice_style") or "clear lecture voice"),
    )
    block = LectureEditBlock(
        block_id=block_id,
        block_type="walkthrough",
        source_time=None,
        source_start=start_time,
        source_end=end_time,
        output_duration_sec=round(max(end_time - start_time, estimated), 2),
        hold_frame_id=None,
        hold_frame_path=None,
        visual_asset_path=None,
        visual_source_path=None,
        narration_text_path=narration_text_path,
        narration_audio_path=narration_audio_path,
        resume_source_time=end_time,
        script_chunk_id=block_id,
        segment_id=segment.segment_id,
        title=title,
        concept_ids=[],
        event_ids=event_ids,
        voice_style=note.voice_guidance,
    )
    chunk = ScriptChunk(
        chunk_id=block_id,
        segment_id=segment.segment_id,
        start_time=start_time,
        end_time=end_time,
        narration=narration,
        estimated_duration_sec=estimated,
        target_duration_sec=target,
        concept_ids=[],
        voice_style=note.voice_guidance,
        block_type="walkthrough",
        narration_text_path=narration_text_path,
        narration_audio_path=narration_audio_path,
    )
    blocks.append(block)
    chunks.append(chunk)
    segments.append(segment)
    notes.append(note)


def _build_edit_plan_blocks(
    context: StageContext,
    timeline: list[LectureTimelineEvent],
    concept_requests: list[ConceptRequest],
    lecture_plan: dict[str, object],
    concept_explanations: dict[str, dict[str, object]],
) -> tuple[list[LectureSegment], list[TeachingNote], list[ScriptChunk], list[LectureEditBlock]]:
    frames = load_frames(context.run_paths.frame_manifest_path) if context.run_paths.frame_manifest_path.exists() else []
    timeline_by_id = _events_by_id(timeline)
    requests_by_key = _requests_by_key(concept_requests)
    sections = _sort_sections(lecture_plan, timeline)
    inserted_concepts: set[str] = set()
    segments: list[LectureSegment] = []
    notes: list[TeachingNote] = []
    chunks: list[ScriptChunk] = []
    blocks: list[LectureEditBlock] = []

    for section in sections:
        events = _section_events(section, timeline_by_id)
        event_ids = [event.event_id for event in events] or [str(item) for item in _list_value(section.get("event_ids"))]
        requested_values = [*_list_value(section.get("pre_roll_concepts")), *_list_value(section.get("inline_concepts"))]
        requested_keys = [str(key) for key in requested_values if str(key)]
        for concept_key in requested_keys:
            if concept_key in inserted_concepts:
                continue
            request = requests_by_key.get(concept_key)
            if not request:
                continue
            explanation = str(concept_explanations.get(concept_key, {}).get("text") or _concept_explanation_text(request))
            _append_concept_block(context, blocks, chunks, segments, notes, request, explanation, frames, section, event_ids)
            inserted_concepts.add(concept_key)
        _append_walkthrough_block(context, blocks, chunks, segments, notes, section, events)

    if not sections and not timeline:
        return segments, notes, chunks, blocks

    fallback_section = sections[-1] if sections else {"start_time": timeline[-1].end_time if timeline else 0.0, "event_ids": []}
    for request in concept_requests:
        if request.concept_key in inserted_concepts:
            continue
        explanation = str(concept_explanations.get(request.concept_key, {}).get("text") or _concept_explanation_text(request))
        section = {
            "start_time": request.start_time,
            "end_time": request.end_time,
            "event_ids": [request.first_event_id],
            "title": request.concept,
            "voice_style": "slow beginner concept explanation",
        }
        if not section.get("event_ids"):
            section = fallback_section
        _append_concept_block(context, blocks, chunks, segments, notes, request, explanation, frames, section, [request.first_event_id])
        inserted_concepts.add(request.concept_key)
    return segments, notes, chunks, blocks


def _speakable_markdown(markdown_lines: list[str]) -> list[str]:
    cleaned: list[str] = []
    for line in markdown_lines:
        if line.startswith("Generated from run"):
            continue
        cleaned.append(line.replace("`", ""))
    return cleaned


def _narration(note: TeachingNote) -> str:
    parts = [
        *note.concept_explanations,
        note.student_takeaway,
        note.technical_context,
    ]
    if note.warning:
        parts.append(note.warning)
    unique = list(dict.fromkeys(part for part in parts if part))
    return " ".join(unique).strip()


def _estimate_duration(text: str) -> float:
    words = [word for word in text.split() if word.strip()]
    return round(max(1.0, len(words) / WORDS_PER_SECOND), 2)


def _narration_key(text: str) -> str:
    return " ".join(text.lower().split())


def _script_quality(chunks: list[ScriptChunk], notes: list[TeachingNote]) -> dict[str, object]:
    keys = [_narration_key(chunk.narration) for chunk in chunks]
    duplicate_count = len(keys) - len(set(keys))
    long_chunks = [chunk for chunk in chunks if len(chunk.narration) > 900]
    unsupported_terms = ("ocr", "confidence", "analysis system", "uncertainty")
    unsupported_mentions = [
        chunk.chunk_id
        for chunk in chunks
        if any(term in chunk.narration.lower() for term in unsupported_terms)
    ]
    empty_evidence_notes = [note.note_id for note in notes if not note.visible_evidence.strip()]
    warnings: list[str] = []
    if duplicate_count:
        warnings.append("Some narration chunks are duplicates and may sound repetitive.")
    if long_chunks:
        warnings.append("Some narration chunks are long and should be split before voice synthesis.")
    if unsupported_mentions:
        warnings.append("Some narration mentions internal analysis terms.")
    if empty_evidence_notes:
        warnings.append("Some teaching notes have no visible evidence text.")
    return {
        "status": "warning" if warnings else "pass",
        "chunk_count": len(chunks),
        "duplicate_narration_count": duplicate_count,
        "long_chunk_count": len(long_chunks),
        "max_chunk_chars": max((len(chunk.narration) for chunk in chunks), default=0),
        "unsupported_internal_mentions": unsupported_mentions,
        "empty_evidence_notes": empty_evidence_notes,
        "warnings": warnings,
    }


def _srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, remainder = divmod(millis, 3600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _rewrite_prompt(manifest_run_id: str, segments: list[LectureSegment], notes: list[TeachingNote]) -> str:
    payload = []
    notes_by_segment = {note.segment_id: note for note in notes}
    for segment in segments:
        note = notes_by_segment[segment.segment_id]
        payload.append(
            {
                "heading": f"{format_timestamp(segment.start_time)} - {segment.segment_id}",
                "title": segment.title,
                "visible_evidence": note.visible_evidence,
                "technical_context": note.technical_context,
                "student_takeaway": note.student_takeaway,
                "target_duration_sec": round(max(0.0, segment.end_time - segment.start_time), 2),
            }
        )
    return (
        "Generate a grounded voice-over script for a ROS/URDF screen-recording lesson.\n"
        "Return Markdown only.\n"
        "Keep one section per input item, using the exact heading text as '## {heading}'.\n"
        "Write one natural paragraph per section in first person, as if the instructor is narrating their own actions.\n"
        "Do not mention OCR, confidence, evidence, the analysis system, or uncertainty.\n"
        "Do not invent commands, file names, ROS topics, or numeric values that are not present in the input.\n"
        "It is fine to explain general URDF concepts grounded by the visible evidence.\n"
        f"Run id: {manifest_run_id}\n\n"
        "Input sections:\n"
        + "\n".join(
            f"- heading: {item['heading']}\n"
            f"  title: {item['title']}\n"
            f"  visible_evidence: {item['visible_evidence']}\n"
            f"  technical_context: {item['technical_context']}\n"
            f"  student_takeaway: {item['student_takeaway']}\n"
            f"  target_duration_sec: {item['target_duration_sec']}"
            for item in payload
        )
    )


def _valid_rewrite(text: str, segments: list[LectureSegment]) -> bool:
    lowered = text.lower()
    forbidden = (
        "would you like",
        "structured summary",
        "key sections",
        "best practices",
        "tools and resources",
        "final thoughts",
    )
    if any(item in lowered for item in forbidden):
        return False
    expected_headings = [f"## {format_timestamp(segment.start_time)} - {segment.segment_id}" for segment in segments]
    return all(heading in text for heading in expected_headings)



def _load_optional_concept_requests(context: StageContext) -> list[ConceptRequest]:
    if not context.run_paths.concept_requests_path.exists():
        return []
    return load_concept_requests(context.run_paths.concept_requests_path)


def _load_optional_lecture_plan(context: StageContext) -> dict[str, object]:
    if not context.run_paths.lecture_plan_path.exists():
        return {}
    return load_lecture_plan(context.run_paths.lecture_plan_path)


def _generate_script(
    context: StageContext,
    concept_requests: list[ConceptRequest],
    lecture_plan: dict[str, object],
    concept_explanations: dict[str, dict[str, object]],
) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    timeline = load_lecture_timeline(context.run_paths.lecture_timeline_path)
    segments, notes, chunks, edit_blocks = _build_edit_plan_blocks(
        context,
        timeline,
        concept_requests,
        lecture_plan,
        concept_explanations,
    )
    block_duration_by_id = {block.block_id: block.output_duration_sec for block in edit_blocks}

    markdown_lines = [
        "# Lecture Script",
        "",
        f"Generated from run `{manifest.run_id}`.",
        "",
    ]
    voice_ready_lines = [
        "# Lecture Ready Transcript",
        "",
    ]
    srt_lines: list[str] = []
    output_cursor = 0.0
    for index, chunk in enumerate(chunks, start=1):
        heading = f"{format_timestamp(chunk.start_time)} - {chunk.segment_id}"
        markdown_lines.append(f"## {heading}")
        markdown_lines.append("")
        markdown_lines.append(chunk.narration)
        markdown_lines.append("")
        voice_ready_lines.append(f"## {heading}")
        voice_ready_lines.append("")
        voice_ready_lines.append(chunk.narration)
        voice_ready_lines.append("")
        output_duration = max(chunk.estimated_duration_sec, block_duration_by_id.get(chunk.chunk_id, chunk.estimated_duration_sec))
        srt_lines.extend(
            [
                str(index),
                f"{_srt_time(output_cursor)} --> {_srt_time(output_cursor + output_duration)}",
                chunk.narration,
                "",
            ]
        )
        output_cursor += output_duration

    script_quality = _script_quality(chunks, notes)
    script_quality_path = context.run_paths.reports_dir / "script_quality.json"
    edit_plan = {
        "run_id": manifest.run_id,
        "version": 2,
        "strategy": "timeline_directed_lecture_reconstruction_mvp",
        "source_video_path": manifest.source_video_path,
        "source_duration_sec": manifest.duration_sec,
        "block_count": len(edit_blocks),
        "estimated_output_duration_sec": round(sum(block.output_duration_sec for block in edit_blocks), 3),
        "concept_request_count": len(concept_requests),
        "concepts_covered": sorted({concept_id for block in edit_blocks for concept_id in block.concept_ids}),
        "generic_visual_count": sum(1 for block in edit_blocks if block.visual_is_generic),
        "blocks": [block.to_dict() for block in edit_blocks],
    }

    rewrite_prompt = _rewrite_prompt(manifest.run_id, segments, notes)
    rewritten_script = ""
    generation_config = context.config["generation"]
    if generation_config.get("enable_text_rewrite"):
        client = OllamaClient(context.config["models"]["ollama_host"], context.config["models"]["text_model"])
        if client.available():
            rewritten_script = client.generate(rewrite_prompt) or ""
            if rewritten_script and not _valid_rewrite(rewritten_script, segments):
                rewritten_script = ""

    write_json(
        context.run_paths.script_generation_context_path,
        {
            "run_id": manifest.run_id,
            "timeline_event_count": len(timeline),
            "script_segment_count": len(segments),
            "concept_request_count": len(concept_requests),
            "words_per_second": WORDS_PER_SECOND,
            "text_rewrite_enabled": bool(generation_config.get("enable_text_rewrite")),
            "text_rewrite_model": context.config["models"]["text_model"],
            "text_rewrite_succeeded": bool(rewritten_script),
            "text_rewrite_prompt": rewrite_prompt,
            "timeline": [event.to_dict() for event in timeline],
            "concept_requests": [request.to_dict() for request in concept_requests],
            "lecture_plan": lecture_plan,
            "teaching_notes": [note.to_dict() for note in notes],
            "script_quality": script_quality,
            "output_paths": {
                "lecture_script": str(context.run_paths.lecture_script_path),
                "lecture_ready_transcript": str(context.run_paths.lecture_ready_transcript_path),
                "script_chunks": str(context.run_paths.script_chunks_path),
                "subtitles": str(context.run_paths.subtitles_path),
                "lecture_edit_plan": str(context.run_paths.lecture_edit_plan_path),
            },
        },
    )
    write_json(script_quality_path, script_quality)
    write_json(context.run_paths.lecture_segments_path, [segment.to_dict() for segment in segments])
    write_jsonl(context.run_paths.teaching_notes_path, [note.to_dict() for note in notes])
    write_jsonl(context.run_paths.script_chunks_path, [chunk.to_dict() for chunk in chunks])
    write_json(context.run_paths.lecture_edit_plan_path, edit_plan)
    if rewritten_script:
        markdown_lines = [
            "# Lecture Script",
            "",
            f"Generated from run `{manifest.run_id}`.",
            "",
            rewritten_script.strip(),
            "",
        ]
    context.run_paths.lecture_script_path.write_text("\n".join(markdown_lines), encoding="utf-8")
    context.run_paths.lecture_ready_transcript_path.write_text(
        "\n".join(_speakable_markdown(voice_ready_lines)),
        encoding="utf-8",
    )
    context.run_paths.subtitles_path.write_text("\n".join(srt_lines), encoding="utf-8")

    for kind, artifact in (
        ("lecture_segments", context.run_paths.lecture_segments_path),
        ("teaching_notes", context.run_paths.teaching_notes_path),
        ("script_generation_context", context.run_paths.script_generation_context_path),
        ("script_chunks", context.run_paths.script_chunks_path),
        ("lecture_script", context.run_paths.lecture_script_path),
        ("lecture_ready_transcript", context.run_paths.lecture_ready_transcript_path),
        ("subtitles", context.run_paths.subtitles_path),
        ("lecture_edit_plan", context.run_paths.lecture_edit_plan_path),
        ("script_quality_report", script_quality_path),
    ):
        record_artifact(context.database_path, manifest.run_id, kind, artifact)

    return {
        "segment_count": len(segments),
        "script_chunk_count": len(chunks),
        "edit_plan_block_count": len(edit_blocks),
        "concept_request_count": len(concept_requests),
        "lecture_script_path": str(context.run_paths.lecture_script_path),
        "lecture_ready_transcript_path": str(context.run_paths.lecture_ready_transcript_path),
        "lecture_edit_plan_path": str(context.run_paths.lecture_edit_plan_path),
        "script_quality_status": script_quality["status"],
        "script_quality_path": str(script_quality_path),
    }


def run(context: StageContext) -> dict[str, object]:
    concept_requests = _load_optional_concept_requests(context)
    lecture_plan = _load_optional_lecture_plan(context)
    explanation_payload = run_component(
        context,
        "14_concept_explainer",
        {
            "concept_requests_path": str(context.run_paths.concept_requests_path),
            "concept_request_count": len(concept_requests),
        },
        lambda: _build_concept_explanations(concept_requests),
    )
    explanations = explanation_payload.get("explanations", {})
    return run_component(
        context,
        "13_script_generator",
        {
            "lecture_timeline_path": str(context.run_paths.lecture_timeline_path),
            "lecture_plan_path": str(context.run_paths.lecture_plan_path),
            "concept_requests_path": str(context.run_paths.concept_requests_path),
        },
        lambda: _generate_script(context, concept_requests, lecture_plan, explanations),
    )
