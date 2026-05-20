# Installation Guide

Screen Instructor is a local-first pipeline for turning one screen recording into a structured lecture script, optional generated narration, and a final MP4.

## 1. System Requirements

Install these tools first:

- Python 3.12
- ffmpeg and ffprobe
- Git
- Optional: NVIDIA GPU drivers and CUDA for faster local voice generation

Check the core tools:

```bash
python3.12 --version
ffmpeg -version
ffprobe -version
git --version
```

## 2. Clone And Create The Environment

```bash
git clone <your-github-repo-url>
cd screen_instructor
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

For development checks:

```bash
python -m pip install -e .[dev]
```

## 3. Optional Local AI Dependencies

The baseline pipeline runs without heavy OCR or LLM packages, using deterministic fallbacks. Install heavier groups only when needed:

```bash
python -m pip install -e .[core]
python -m pip install -e .[ocr]
python -m pip install -e .[full]
```

## 4. Voice Generation Setup

Generated narration uses the local Qwen3 TTS environment under `voice_cloning/qwen3_tts_local/`. The current config expects this reference pair:

```bash
voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav
voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt
```

The `.txt` file must contain the exact spoken transcript for the reference audio. Without both files, `--generate-voice` will fail before assembly so the run does not silently fall back to source audio.

## 5. Run A Video-Only Baseline

```bash
screen-instructor lecture samples/video_b.mp4 --run-id video_b
```

This writes:

```text
workspace/runs/video_b/render/final_lecture.mp4
workspace/runs/video_b/script/lecture_ready_transcript.md
workspace/runs/video_b/logs/
workspace/runs/video_b/components/component_summary.json
```

## 6. Run With Generated Narration

```bash
screen-instructor lecture samples/video_b.mp4 \
  --run-id video_b_voice \
  --generate-voice \
  --voice-ref-audio voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav \
  --voice-ref-text voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt
```

The voice stage writes `audio/blocks/block_*.wav` for edit-plan rendering and also keeps `audio/narration.wav` as a stitched review/backcompat file. The assembly stage prefers complete block audio plus `timeline/lecture_edit_plan.json`; if block audio is missing, it falls back to the legacy source-video render path.

## 7. Resume Or Rerun Specific Stages

Reuse cached artifacts by default:

```bash
screen-instructor lecture samples/video_b.mp4 --run-id video_b --resume
```

Rerun only voice and assembly after improving narration inputs:

```bash
screen-instructor voice --run-id video_b --generate-voice \
  --voice-ref-audio voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav \
  --voice-ref-text voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt
screen-instructor assemble --run-id video_b
```

Run a pipeline slice:

```bash
screen-instructor lecture samples/video_b.mp4 --run-id video_b --from-stage script --to-stage assemble
```

Force one cached stage during a full run:

```bash
screen-instructor lecture samples/video_b.mp4 --run-id video_b --force-stage voice
```

## 8. Inspect Quality And Logs

```bash
cat workspace/runs/video_b/reports/stage_summary.json
cat workspace/runs/video_b/reports/script_quality.json
cat workspace/runs/video_b/reports/ocr_quality.json
cat workspace/runs/video_b/audio/narration_manifest.json
cat workspace/runs/video_b/render/render_manifest.json
screen-instructor review --run-id video_b
```

Open `workspace/runs/video_b/reports/review.html` to inspect component status, logs, OCR samples, events, audio strategy, and final output paths.

## 9. Validate The Project

```bash
python3.12 -B -m unittest discover -s tests
.venv/bin/ruff check src tests
```
