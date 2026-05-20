from __future__ import annotations

from pathlib import Path

from screen_instructor.jsonio import read_json, read_jsonl
from screen_instructor.schemas import (
    ChangeRecord,
    ContextGraph,
    EventRecord,
    FrameLabel,
    FrameSample,
    Manifest,
    OCRBlock,
    RegionCrop,
    Segment,
    SourceBundle,
    TerminalChunk,
    TerminalCommand,
    CodeSnapshot,
    RosSnapshot,
    LectureTimelineEvent,
    ConceptRequest,
    LecturePlanSection,
    LectureSegment,
    TeachingNote,
    ScriptChunk,
    LectureEditBlock,
)


def load_manifest(path: Path) -> Manifest:
    return Manifest(**read_json(path))


def load_segments(path: Path) -> list[Segment]:
    return [Segment(**item) for item in read_json(path)]


def load_frames(path: Path) -> list[FrameSample]:
    return [FrameSample(**item) for item in read_jsonl(path)]


def load_regions(path: Path) -> list[RegionCrop]:
    return [RegionCrop(**item) for item in read_jsonl(path)]


def load_ocr_blocks(path: Path) -> list[OCRBlock]:
    return [OCRBlock(**item) for item in read_jsonl(path)]


def load_labels(path: Path) -> list[FrameLabel]:
    return [FrameLabel(**item) for item in read_jsonl(path)]


def load_changes(path: Path) -> list[ChangeRecord]:
    return [ChangeRecord(**item) for item in read_jsonl(path)]


def load_events(path: Path) -> list[EventRecord]:
    return [EventRecord(**item) for item in read_jsonl(path)]


def load_context_graph(path: Path) -> ContextGraph:
    return ContextGraph(**read_json(path))


def load_source_bundle(path: Path) -> SourceBundle:
    return SourceBundle(**read_json(path))


def load_terminal_commands(path: Path) -> list[TerminalCommand]:
    return [TerminalCommand(**item) for item in read_jsonl(path)]


def load_terminal_chunks(path: Path) -> list[TerminalChunk]:
    return [TerminalChunk(**item) for item in read_jsonl(path)]


def load_code_snapshots(path: Path) -> list[CodeSnapshot]:
    return [CodeSnapshot(**item) for item in read_jsonl(path)]


def load_ros_snapshots(path: Path) -> list[RosSnapshot]:
    return [RosSnapshot(**item) for item in read_jsonl(path)]


def load_lecture_timeline(path: Path) -> list[LectureTimelineEvent]:
    return [LectureTimelineEvent(**item) for item in read_jsonl(path)]


def load_lecture_segments(path: Path) -> list[LectureSegment]:
    return [LectureSegment(**item) for item in read_json(path)]


def load_teaching_notes(path: Path) -> list[TeachingNote]:
    return [TeachingNote(**item) for item in read_jsonl(path)]


def load_script_chunks(path: Path) -> list[ScriptChunk]:
    return [ScriptChunk(**item) for item in read_jsonl(path)]


def load_lecture_edit_plan(path: Path) -> list[LectureEditBlock]:
    payload = read_json(path)
    if isinstance(payload, dict):
        blocks = payload.get("blocks", [])
    else:
        blocks = payload
    if not isinstance(blocks, list):
        return []
    return [LectureEditBlock(**item) for item in blocks if isinstance(item, dict)]



def load_concept_requests(path: Path) -> list[ConceptRequest]:
    return [ConceptRequest(**item) for item in read_jsonl(path)]


def load_lecture_plan(path: Path) -> dict[str, object]:
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected lecture plan object at {path}")
    return payload


def load_lecture_plan_sections(path: Path) -> list[LecturePlanSection]:
    payload = load_lecture_plan(path)
    sections = payload.get("sections", [])
    if not isinstance(sections, list):
        return []
    return [LecturePlanSection(**item) for item in sections if isinstance(item, dict)]
