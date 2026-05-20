# Artifact Contracts

Every stage in Screen Instructor communicates through JSON or JSONL artifacts written into `workspace/runs/<run_id>/`.

## Core Files

- `manifest.json`: ingest metadata, source video facts, and stable video fingerprint
- `media/media_manifest.json`: normalized video access metadata; V1 usually references the source video without transcoding
- `audio/source_audio_manifest.json`: extracted-source-audio status, or explicit missing-audio status for silent videos
- `cache/stage_cache.json`: stage signatures and cached outputs for resumable runs
- `segments.json`: ordered timeline segments
- `frame_manifest.jsonl`: one sampled frame per line
- `regions.jsonl`: crop definitions and crop paths
- `ocr_blocks.jsonl`: OCR output blocks per crop, including quality flags and duplicate-frame clones
- `reports/ocr_quality.json`: OCR quality summary and warning counts
- `frame_labels.jsonl`: frame-level screen type classification
- `changes.jsonl`: low-level changes between adjacent frames
- `events.jsonl`: human-meaningful events
- `context_graph.json`: graph nodes, edges, and rolling state
- `objective_timeline.md`: evidence-first narration
- `conceptual_timeline.md`: interpretation layer
- `final_teaching_transcript.md`: beginner-friendly final output
- `quality_report.json`: evaluation summary

## Lecture Files

The default run path is video-only. `sources/*` artifacts are reserved for developer/debug extraction stages and are not required for normal runs.

- `timeline/lecture_timeline.jsonl`: canonical teaching events merged from visual and non-visual sources
- `timeline/concept_requests.jsonl`: missing concept explanations requested by the concept detector
- `timeline/lecture_plan.json`: planned teaching sections, concept placement, and video controls
- `timeline/lecture_edit_plan.json`: v2 edit decision list for walkthrough clips, concept inserts, block narration, visuals, and resume points
- `timeline/lecture_segments.json`: grouped teaching sections
- `timeline/teaching_notes.jsonl`: evidence, technical context, takeaway, and warning notes per segment
- `script/script_chunks.jsonl`: timed narration chunks
- `script/lecture_script.md`: deterministic lecture script
- `script/lecture_ready_transcript.md`: clean transcript intended for section-by-section TTS
- `script/subtitles.srt`: sidecar subtitles
- `audio/narration_manifest.json`: voice generation readiness, block paths, reference checks, and generation command
- `audio/blocks/*.txt`: v2 per-edit-block voice text
- `audio/blocks/*.wav`: generated v2 per-edit-block narration audio
- `visuals/*.svg` and `visuals/*.png`: deterministic concept explainer surfaces
- `components/component_manifest.json`: component registry for the run
- `components/component_summary.json`: latest status and outputs for executed components
- `components/component_trace.jsonl`: start/finish events for component-level debugging
- `render/render_manifest.json`: assembly decision, chosen audio source, ffmpeg command, and output facts
- `render/final_lecture.mp4`: exported lecture video with generated narration, original audio, or no audio
- `reports/timing_qa.json`: edit-plan concept coverage, block asset coverage, and rendered-duration checks

## Schema Source

The Python dataclasses in `src/screen_instructor/schemas.py` are the source of truth for these contracts.
