from __future__ import annotations

from screen_instructor.artifacts import load_concept_requests, load_lecture_plan, load_lecture_timeline, load_manifest
from screen_instructor.components import run_component
from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.llm import OllamaClient
from screen_instructor.schemas import ConceptRequest, LectureSegment, LectureTimelineEvent, ScriptChunk, TeachingNote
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

    segments: list[LectureSegment] = []
    notes: list[TeachingNote] = []
    chunks: list[ScriptChunk] = []

    grouped_timeline = _group_timeline(timeline)
    last_narration_key = ""
    for index, group in enumerate(grouped_timeline, start=1):
        event_ids = [event.event_id for event in group]
        group_concepts = _concepts_for_events(concept_requests, event_ids)
        concept_texts = [
            str(concept_explanations[request.concept_key]["text"])
            for request in group_concepts
            if request.concept_key in concept_explanations
        ]
        concept_keys = [request.concept_key for request in group_concepts]
        title = _group_title(group)
        technical_context = _technical_context(group)
        if concept_texts:
            technical_context = technical_context + " The concept explanation is included before the screen action so the old lecture becomes easier to follow."
        segment = LectureSegment(
            segment_id=f"lesson_seg_{index:05d}",
            start_time=group[0].start_time,
            end_time=group[-1].end_time,
            title=title,
            event_ids=event_ids,
            teaching_goal=technical_context,
        )
        note = TeachingNote(
            note_id=f"note_{index:05d}",
            segment_id=segment.segment_id,
            visible_evidence=_visible_evidence(group),
            technical_context=technical_context,
            student_takeaway=_student_takeaway(title, group),
            warning="",
            concept_explanations=concept_texts,
            voice_guidance=_voice_style_for_group(lecture_plan, event_ids),
        )
        narration = _narration(note)
        target_duration = round(max(0.0, segment.end_time - segment.start_time), 2)
        by_event = _plan_sections_by_event(lecture_plan)
        planned_targets = [
            float(by_event[event_id]["target_duration_sec"])
            for event_id in event_ids
            if event_id in by_event and "target_duration_sec" in by_event[event_id]
        ]
        if planned_targets:
            target_duration = round(sum(planned_targets), 2)
        narration_key = _narration_key(narration)
        if chunks and narration_key == last_narration_key and not concept_texts:
            previous_segment = segments[-1]
            previous_note = notes[-1]
            previous_chunk = chunks[-1]
            previous_segment.end_time = segment.end_time
            previous_segment.event_ids.extend(event_ids)
            previous_chunk.end_time = segment.end_time
            previous_chunk.target_duration_sec = round(previous_chunk.target_duration_sec + target_duration, 2)
            if note.visible_evidence and note.visible_evidence not in previous_note.visible_evidence:
                previous_note.visible_evidence = f"{previous_note.visible_evidence} | {note.visible_evidence}"
            continue
        chunks.append(
            ScriptChunk(
                chunk_id=f"script_{len(chunks) + 1:05d}",
                segment_id=segment.segment_id,
                start_time=segment.start_time,
                end_time=segment.end_time,
                narration=narration,
                estimated_duration_sec=_estimate_duration(narration),
                target_duration_sec=target_duration,
                concept_ids=concept_keys,
                voice_style=note.voice_guidance,
            )
        )
        segments.append(segment)
        notes.append(note)
        last_narration_key = narration_key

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
        srt_lines.extend(
            [
                str(index),
                f"{_srt_time(chunk.start_time)} --> {_srt_time(max(chunk.end_time, chunk.start_time + chunk.estimated_duration_sec))}",
                chunk.narration,
                "",
            ]
        )

    script_quality = _script_quality(chunks, notes)
    script_quality_path = context.run_paths.reports_dir / "script_quality.json"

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
            },
        },
    )
    write_json(script_quality_path, script_quality)
    write_json(context.run_paths.lecture_segments_path, [segment.to_dict() for segment in segments])
    write_jsonl(context.run_paths.teaching_notes_path, [note.to_dict() for note in notes])
    write_jsonl(context.run_paths.script_chunks_path, [chunk.to_dict() for chunk in chunks])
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
        ("script_quality_report", script_quality_path),
    ):
        record_artifact(context.database_path, manifest.run_id, kind, artifact)

    return {
        "segment_count": len(segments),
        "script_chunk_count": len(chunks),
        "concept_request_count": len(concept_requests),
        "lecture_script_path": str(context.run_paths.lecture_script_path),
        "lecture_ready_transcript_path": str(context.run_paths.lecture_ready_transcript_path),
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
