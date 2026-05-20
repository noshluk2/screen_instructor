# Screen Instructor

Screen Instructor is a local-first pipeline for turning long screen recordings of code, terminals, RViz, and Gazebo into structured evidence artifacts and beginner-friendly transcripts.

The repository currently implements the first runnable V1 scaffold:

- a `screen-instructor` CLI,
- run-scoped artifacts under `workspace/runs/<run_id>/`,
- JSON and JSONL contracts between every stage,
- SQLite metadata persistence,
- dependency-aware fallbacks so the pipeline still runs before OCR/VLM dependencies are installed.

## Component Architecture

The long-term system is organized as a sequence of replaceable components rather than one black-box model. Each component has a narrow responsibility, writes artifacts, and can be improved independently.

Current target flow:

```text
screen recording
  -> input intake and media normalization
  -> timeline segmentation
  -> adaptive frame and region sampling
  -> OCR and visual parsing from the video
  -> event/change understanding
  -> evidence graph and concept memory
  -> lecture planner
  -> video controller plan
  -> script generator
  -> concept explainer and visual explainer surfaces
  -> review and quality scoring
  -> voice generation
  -> assembly/export that chooses generated audio, original audio, or video-only output
```

The component map is documented in [docs/component_pipeline.md](docs/component_pipeline.md). The next audio-quality improvements are tracked in [docs/lecture_audio_improvement_roadmap.md](docs/lecture_audio_improvement_roadmap.md). The voice-cloning baseline that produced the current best result is documented in [docs/components/voice_generation.md](docs/components/voice_generation.md).

## Quick Start

```bash
cd /home/luqman/repos/screen_instructor
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
screen-instructor --help
```

Full setup, voice-generation, resume, and validation instructions are in [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Pipeline Stages

The default product path is video-only. `lecture` and `run` require only a screen recording and write a complete lecture MP4. The CLI exposes these primary stages:

- `ingest`
- `segment`
- `sample`
- `regions`
- `ocr`
- `classify`
- `changes`
- `events`
- `timeline`
- `concepts`
- `plan`
- `script`
- `graph`
- `write`
- `voice`
- `assemble`
- `evaluate`
- `review`
- `run`
- `lecture`

Each stage reads the previous stage's artifacts and writes its own contract file into the active run directory.

The simplest workflow is a single video-path command:

```bash
screen-instructor lecture data/inputs/videos/session.mp4
```

That command prints one start/completion block per component stage, including the stage log path and the main artifacts written by that step. When it finishes, it prints the final lecture video path, the audio strategy used, and the script/explanation artifact path.

You can still provide a stable run id when you want repeatable output paths:

```bash
screen-instructor lecture data/inputs/videos/session.mp4 --run-id lecture_session
```

To synthesize new narration before assembly, pass `--generate-voice` and an explicit reference voice pair:

```bash
screen-instructor lecture data/inputs/videos/session.mp4 \
  --run-id lecture_session \
  --generate-voice \
  --voice-ref-audio voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav \
  --voice-ref-text voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt
```

The older `run` command is still supported and now uses the same readable progress output unless `--print-summary` is requested:

```bash
screen-instructor run --video data/inputs/videos/session.mp4 --run-id lecture_session
```

For each run, inspect these files first:

- `workspace/runs/<run_id>/logs/` for per-stage logs
- `workspace/runs/<run_id>/components/component_summary.json` for component-level outputs
- `workspace/runs/<run_id>/timeline/lecture_edit_plan.json` for the edit decision list used by v2 assembly
- `workspace/runs/<run_id>/script/lecture_ready_transcript.md` for the narration script and inserted explanations
- `workspace/runs/<run_id>/audio/narration_manifest.json` for block voice readiness and generation details
- `workspace/runs/<run_id>/reports/timing_qa.json` for edit-plan coverage and timing checks
- `workspace/runs/<run_id>/render/final_lecture.mp4` for the completed video

Assembly now prefers `timeline/lecture_edit_plan.json` when every block has generated audio under `audio/blocks/`. If block audio is not ready yet, it falls back to the legacy behavior: use `audio/narration.wav` when available, preserve original lecture audio when present, or write a video-only lecture.

Developer/debug source extraction commands still exist for experiments, but they are not part of the default `run` or `lecture` path. The default pipeline must infer lecture structure from the screen recording itself.

## Repository Layout

```text
configs/                 Runtime configuration files with .yaml extension
docs/schemas/            Artifact contract overview
notebooks/               Manual QA workflow notes
src/screen_instructor/   Application package
tests/                   Unit and integration coverage
workspace/               Generated per-run artifacts and SQLite index
plan/                    Original system design documents
voice_cloning/           Local Qwen3 TTS voice-cloning environment
```

## Dependency Strategy

The package is intentionally stdlib-first for the scaffold so that the CLI, artifact writing, and automated tests work before the heavier local AI stack is installed.

When available, the pipeline will use:

- `scenedetect` for richer segmentation
- `PaddleOCR` for primary OCR
- `docTR` for verification OCR
- `Ollama` for local text and vision enrichment

If those dependencies are missing, the pipeline marks the related stages as partial and falls back to deterministic heuristics instead of failing outright.
