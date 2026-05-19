# Screen Instructor Upgrade Plan: ROS2 Lecture Reconstruction + Voice-Cloned Video

## Summary

Shift the repo from a screen-recording transcript scaffold into an offline-first technical lecture reconstruction system.

The upgraded flow is:

```text
screen_recording.mp4
+ workspace/code files
+ terminal logs
+ git diffs
+ ROS2 runtime snapshots
+ RViz/Gazebo config/log evidence
+ selected screenshots/OCR/VLM summaries
+ voice reference audio

-> structured lecture_timeline.jsonl
-> SQLite + JSONL lecture memory
-> segment teaching plan
-> narration script
-> Qwen3 voice-cloned narration
-> synced lecture video
```

The existing visual pipeline should be preserved and extended. Current stages already provide the useful backbone: ingest, segment, frame sampling, crops, OCR, classification, change detection, events, graph, writing, and evaluation.

## Next 10 Environment And Setup Steps

1. Create the main repo virtualenv at `.venv` with Python 3.12.
2. Install GPU-compatible PyTorch in `.venv` using the CUDA 12.8 wheel line, matching the working Qwen3 voice environment.
3. Install core pipeline dependencies: `scenedetect[opencv]`, `ollama`, `soundfile`, `numpy`, `pillow`, `opencv-python`, and `pyyaml`.
4. Validate the current repo pipeline and tests before adding new behavior.
5. Validate Qwen3 voice cloning independently in `voice_cloning/qwen3_tts_local/.venv`.
6. Normalize Qwen3 paths so repo-local paths are used instead of hardcoded `~/qwen3_tts_local`.
7. Add setup config files for voice and external source extraction.
8. Add `screen-instructor doctor` to check ffmpeg, ffprobe, ROS2, GPU, PyTorch CUDA, optional OCR/VLM dependencies, Qwen3 TTS, model files, voice refs, and disk space.
9. Standardize local input folders under `data/inputs/` while keeping generated artifacts under `workspace/runs/<run_id>/`.
10. After setup passes, add the new timeline, script, narrate, and render stages.

## Target Pipeline

```text
ingest
collect_sources
segment
sample
regions
ocr
vlm
classify
changes
extract_code
extract_terminal
extract_ros
timeline
memory
script
narrate
render
evaluate
```

The existing `run` command should remain video-only compatible. Missing source inputs should produce partial artifacts and warnings, not hard failures.

## Planned Artifacts

```text
sources/source_bundle.json
sources/terminal_commands.jsonl
sources/terminal_chunks.jsonl
sources/code_snapshot.jsonl
sources/git_diff_summary.json
sources/ros_snapshots.jsonl
sources/rviz_state.json
sources/gazebo_state.json

visual/vlm_observations.jsonl

timeline/lecture_timeline.jsonl
timeline/lecture_segments.json
timeline/teaching_notes.jsonl

memory/lecture_memory.sqlite_summary.json
memory/retrieval_chunks.jsonl

script/lecture_script.md
script/script_chunks.jsonl
script/subtitles.srt

audio/narration_manifest.json
audio/chunks/*.wav
audio/narration.wav

render/render_manifest.json
render/final_lecture.mp4
```

## Core Design Decisions

- Offline-local MVP first.
- SQLite + JSONL are canonical memory.
- Vector search and RAG-Anything are optional retrieval accelerators later.
- VLM is enrichment only; OCR, terminal logs, code files, git diffs, ROS snapshots, and configs take precedence.
- Voice cloning uses the repo-local Qwen3 setup first.
- Voice cloning requires explicit reference audio and exact transcript for each run.
- `flash_attn` remains optional.
- Use PyTorch CUDA 12.8 wheels for RTX 5060 Ti because that stack is already working in the Qwen3 environment.

## Implementation Phases

### Phase 1: Setup And Diagnostics

- Add `configs/voice.yaml` and `configs/sources.yaml`.
- Add `screen-instructor doctor`.
- Create and validate `.venv`.
- Verify RTX 5060 Ti CUDA availability.
- Verify Qwen3 local TTS environment and models.

### Phase 2: Source Collection

- Add optional source inputs for workspace folder, terminal log, course outline, rosbag, RViz config, and Gazebo log.
- Add source extraction stages for code, terminal, and ROS data.
- Store source artifacts under `workspace/runs/<run_id>/sources/`.

### Phase 3: Lecture Timeline

- Add `lecture_timeline.jsonl` as the central product object.
- Merge visual events, OCR, VLM observations, terminal commands, code context, git diff summaries, ROS snapshots, RViz state, and Gazebo state.
- Prefer exact source evidence over VLM interpretation when sources conflict.

### Phase 4: Script Generation

- Generate lecture segments, teaching notes, timed narration chunks, Markdown script, and SRT subtitles.
- Use Ollama when available.
- Provide deterministic fallback narration when no LLM is available.

### Phase 5: Narration And Rendering

- Add a replaceable TTS provider interface.
- Implement `Qwen3LocalVoiceProvider` using `voice_cloning/qwen3_tts_local`.
- Add `narrate` and `render` stages.
- Render `final_lecture.mp4` with ffmpeg.

## Acceptance Criteria

- Existing video-only pipeline still passes.
- `screen-instructor doctor` reports local readiness without requiring heavy optional dependencies.
- RTX 5060 Ti is detected from the main repo environment after setup.
- Qwen3 voice environment is detected and can run on CUDA.
- Missing optional OCR/VLM/voice dependencies produce warnings, not crashes.
- New setup work avoids duplicate model downloads and keeps the existing Qwen3 model files in place.
