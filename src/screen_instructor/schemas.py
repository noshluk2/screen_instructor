from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class Manifest:
    run_id: str
    video_id: str
    source_video_path: str
    fps: float
    width: int
    height: int
    duration_sec: float
    frame_count: int
    has_audio: bool
    created_at: str
    notes: list[str] = field(default_factory=list)
    video_fingerprint: str = ""
    media_manifest_path: str | None = None
    source_audio_manifest_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Segment:
    segment_id: str
    t_start: float
    t_end: float
    segment_type: str
    reason: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FrameSample:
    frame_id: str
    timestamp: float
    path: str
    segment_id: str
    screen_type_hint: str
    content_hash: str = ""
    duplicate_of: str | None = None
    sample_reason: str = ""
    is_duplicate: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RegionCrop:
    crop_id: str
    frame_id: str
    frame_path: str
    region_type: str
    x: int
    y: int
    width: int
    height: int
    path: str
    confidence: float = 1.0
    reused_from_crop_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class OCRBlock:
    block_id: str
    frame_id: str
    segment_id: str
    region_type: str
    timestamp: float
    text: str
    confidence: float
    engine: str
    verifier_used: bool = False
    quality_flags: list[str] = field(default_factory=list)
    source_block_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FrameLabel:
    frame_id: str
    timestamp: float
    screen_type: str
    confidence: float
    evidence: list[str]
    screen_category: str = "unknown"
    screen_subtype: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ChangeRecord:
    change_id: str
    from_frame: str
    to_frame: str
    timestamp_start: float
    timestamp_end: float
    change_type: str
    summary: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class EventRecord:
    event_id: str
    t_start: float
    t_end: float
    screen_type: str
    event_type: str
    title: str
    summary: str
    evidence: list[str]
    confidence: float
    linked_prior_events: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ContextGraph:
    run_id: str
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    state: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SourceBundle:
    run_id: str
    workspace_folder: str | None = None
    terminal_log: str | None = None
    course_outline: str | None = None
    rosbag: str | None = None
    rviz_config: str | None = None
    gazebo_log: str | None = None
    voice_ref_audio: str | None = None
    voice_ref_text: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TerminalCommand:
    command_id: str
    command: str
    output_excerpt: str
    category: str
    status: str
    evidence_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TerminalChunk:
    chunk_id: str
    text: str
    category: str
    evidence_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CodeSnapshot:
    file_id: str
    path: str
    relative_path: str
    role: str
    size_bytes: int
    sha256: str
    excerpt: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RosSnapshot:
    snapshot_id: str
    source: str
    nodes: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    frames: list[str] = field(default_factory=list)
    summary: str = ""
    evidence_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LectureTimelineEvent:
    event_id: str
    start_time: float
    end_time: float
    event_type: str
    active_app: str
    title: str
    visual_summary: str
    ocr_text: list[str]
    terminal_context: list[dict[str, Any]]
    code_context: list[dict[str, Any]]
    ros_context: dict[str, list[str]]
    teaching_intent: str
    confidence: float
    evidence: list[dict[str, str]]
    uncertainties: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ConceptRequest:
    request_id: str
    concept_key: str
    concept: str
    first_event_id: str
    start_time: float
    end_time: float
    trigger_text: str
    explanation_goal: str
    priority: str
    insertion_policy: str
    prerequisites: list[str]
    evidence: list[dict[str, str]]
    status: str = "requested"
    already_explained: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LecturePlanSection:
    section_id: str
    start_time: float
    end_time: float
    title: str
    event_ids: list[str]
    pre_roll_concepts: list[str]
    inline_concepts: list[str]
    teaching_goal: str
    video_action: str
    voice_style: str
    target_duration_sec: float
    evidence: list[dict[str, str]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LectureSegment:
    segment_id: str
    start_time: float
    end_time: float
    title: str
    event_ids: list[str]
    teaching_goal: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TeachingNote:
    note_id: str
    segment_id: str
    visible_evidence: str
    technical_context: str
    student_takeaway: str
    warning: str
    concept_explanations: list[str] = field(default_factory=list)
    voice_guidance: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ScriptChunk:
    chunk_id: str
    segment_id: str
    start_time: float
    end_time: float
    narration: str
    estimated_duration_sec: float
    target_duration_sec: float
    concept_ids: list[str] = field(default_factory=list)
    voice_style: str = "clear lecture voice"
    block_type: str = "walkthrough"
    narration_text_path: str | None = None
    narration_audio_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LectureEditBlock:
    block_id: str
    block_type: str
    source_time: float | None
    source_start: float | None
    source_end: float | None
    output_duration_sec: float
    hold_frame_id: str | None
    hold_frame_path: str | None
    visual_asset_path: str | None
    visual_source_path: str | None
    narration_text_path: str
    narration_audio_path: str
    resume_source_time: float | None
    script_chunk_id: str
    segment_id: str
    title: str
    concept_ids: list[str] = field(default_factory=list)
    event_ids: list[str] = field(default_factory=list)
    voice_style: str = "clear lecture voice"
    source_insertion_policy: str | None = None
    visual_template_key: str | None = None
    visual_is_generic: bool = False
    measured_audio_duration_sec: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
