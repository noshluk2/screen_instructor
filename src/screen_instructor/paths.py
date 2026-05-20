from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class RunPaths:
    repo_root: Path
    run_id: str
    run_dir: Path
    frames_dir: Path
    crops_dir: Path
    clips_dir: Path
    reports_dir: Path
    logs_dir: Path
    sources_dir: Path
    visual_dir: Path
    visuals_dir: Path
    media_dir: Path
    cache_dir: Path
    timeline_dir: Path
    memory_dir: Path
    script_dir: Path
    components_dir: Path
    audio_dir: Path
    audio_blocks_dir: Path
    render_dir: Path
    manifest_path: Path
    media_manifest_path: Path
    source_audio_path: Path
    source_audio_manifest_path: Path
    stage_cache_path: Path
    segments_path: Path
    frame_manifest_path: Path
    regions_path: Path
    ocr_path: Path
    labels_path: Path
    changes_path: Path
    events_path: Path
    graph_path: Path
    chapter_summary_path: Path
    objective_path: Path
    conceptual_path: Path
    final_transcript_path: Path
    quality_report_path: Path
    ocr_quality_report_path: Path
    stage_summary_path: Path
    component_manifest_path: Path
    component_summary_path: Path
    component_trace_path: Path
    source_bundle_path: Path
    terminal_commands_path: Path
    terminal_chunks_path: Path
    code_snapshot_path: Path
    git_diff_summary_path: Path
    ros_snapshots_path: Path
    rviz_state_path: Path
    gazebo_state_path: Path
    vlm_observations_path: Path
    lecture_timeline_path: Path
    concept_requests_path: Path
    lecture_plan_path: Path
    lecture_edit_plan_path: Path
    lecture_segments_path: Path
    teaching_notes_path: Path
    lecture_script_path: Path
    lecture_ready_transcript_path: Path
    script_generation_context_path: Path
    script_chunks_path: Path
    subtitles_path: Path
    narration_manifest_path: Path
    narration_path: Path
    timing_qa_path: Path
    render_manifest_path: Path
    final_lecture_path: Path


def discover_repo_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in (current, *current.parents):
        if (candidate / "configs").exists() and (candidate / "src").exists():
            return candidate
    raise FileNotFoundError("Could not locate repository root containing configs/ and src/.")


def build_run_paths(repo_root: Path, run_id: str, workspace_dir: str = "workspace") -> RunPaths:
    workspace = repo_root / workspace_dir
    run_dir = workspace / "runs" / run_id
    return RunPaths(
        repo_root=repo_root,
        run_id=run_id,
        run_dir=run_dir,
        frames_dir=run_dir / "frames",
        crops_dir=run_dir / "crops",
        clips_dir=run_dir / "clips",
        reports_dir=run_dir / "reports",
        logs_dir=run_dir / "logs",
        sources_dir=run_dir / "sources",
        visual_dir=run_dir / "visual",
        visuals_dir=run_dir / "visuals",
        media_dir=run_dir / "media",
        cache_dir=run_dir / "cache",
        timeline_dir=run_dir / "timeline",
        memory_dir=run_dir / "memory",
        script_dir=run_dir / "script",
        components_dir=run_dir / "components",
        audio_dir=run_dir / "audio",
        audio_blocks_dir=run_dir / "audio" / "blocks",
        render_dir=run_dir / "render",
        manifest_path=run_dir / "manifest.json",
        media_manifest_path=run_dir / "media" / "media_manifest.json",
        source_audio_path=run_dir / "audio" / "source_audio.wav",
        source_audio_manifest_path=run_dir / "audio" / "source_audio_manifest.json",
        stage_cache_path=run_dir / "cache" / "stage_cache.json",
        segments_path=run_dir / "segments.json",
        frame_manifest_path=run_dir / "frame_manifest.jsonl",
        regions_path=run_dir / "regions.jsonl",
        ocr_path=run_dir / "ocr_blocks.jsonl",
        labels_path=run_dir / "frame_labels.jsonl",
        changes_path=run_dir / "changes.jsonl",
        events_path=run_dir / "events.jsonl",
        graph_path=run_dir / "context_graph.json",
        chapter_summary_path=run_dir / "chapter_summary.md",
        objective_path=run_dir / "objective_timeline.md",
        conceptual_path=run_dir / "conceptual_timeline.md",
        final_transcript_path=run_dir / "final_teaching_transcript.md",
        quality_report_path=run_dir / "quality_report.json",
        ocr_quality_report_path=run_dir / "reports" / "ocr_quality.json",
        stage_summary_path=run_dir / "reports" / "stage_summary.json",
        component_manifest_path=run_dir / "components" / "component_manifest.json",
        component_summary_path=run_dir / "components" / "component_summary.json",
        component_trace_path=run_dir / "components" / "component_trace.jsonl",
        source_bundle_path=run_dir / "sources" / "source_bundle.json",
        terminal_commands_path=run_dir / "sources" / "terminal_commands.jsonl",
        terminal_chunks_path=run_dir / "sources" / "terminal_chunks.jsonl",
        code_snapshot_path=run_dir / "sources" / "code_snapshot.jsonl",
        git_diff_summary_path=run_dir / "sources" / "git_diff_summary.json",
        ros_snapshots_path=run_dir / "sources" / "ros_snapshots.jsonl",
        rviz_state_path=run_dir / "sources" / "rviz_state.json",
        gazebo_state_path=run_dir / "sources" / "gazebo_state.json",
        vlm_observations_path=run_dir / "visual" / "vlm_observations.jsonl",
        lecture_timeline_path=run_dir / "timeline" / "lecture_timeline.jsonl",
        concept_requests_path=run_dir / "timeline" / "concept_requests.jsonl",
        lecture_plan_path=run_dir / "timeline" / "lecture_plan.json",
        lecture_edit_plan_path=run_dir / "timeline" / "lecture_edit_plan.json",
        lecture_segments_path=run_dir / "timeline" / "lecture_segments.json",
        teaching_notes_path=run_dir / "timeline" / "teaching_notes.jsonl",
        lecture_script_path=run_dir / "script" / "lecture_script.md",
        lecture_ready_transcript_path=run_dir / "script" / "lecture_ready_transcript.md",
        script_generation_context_path=run_dir / "script" / "script_generation_context.json",
        script_chunks_path=run_dir / "script" / "script_chunks.jsonl",
        subtitles_path=run_dir / "script" / "subtitles.srt",
        narration_manifest_path=run_dir / "audio" / "narration_manifest.json",
        narration_path=run_dir / "audio" / "narration.wav",
        timing_qa_path=run_dir / "reports" / "timing_qa.json",
        render_manifest_path=run_dir / "render" / "render_manifest.json",
        final_lecture_path=run_dir / "render" / "final_lecture.mp4",
    )


def ensure_run_directories(paths: RunPaths) -> None:
    for directory in (
        paths.run_dir,
        paths.frames_dir,
        paths.crops_dir,
        paths.clips_dir,
        paths.reports_dir,
        paths.logs_dir,
        paths.sources_dir,
        paths.visual_dir,
        paths.visuals_dir,
        paths.media_dir,
        paths.cache_dir,
        paths.timeline_dir,
        paths.memory_dir,
        paths.script_dir,
        paths.components_dir,
        paths.audio_dir,
        paths.audio_dir / "chunks",
        paths.audio_blocks_dir,
        paths.render_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
