# Voice Generation Component

This component converts the final lecture script into spoken audio in the instructor's voice. It runs near the end of the pipeline, after the script generator, concept explainer, and video controller plan have stabilized the lecture content.

## Current Status

The current baseline is considered the best working setup in this repo.

Generated outputs:

- `workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.wav`
- `workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.mp3`

Reference assets:

- `voice_cloning/qwen3_tts_local/luqman-dataset.mp4`
- `voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav`
- `voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt`

Generator:

- `voice_cloning/qwen3_tts_local/generate_lecture_voice.py`

## Why The Latest Output Improved

The first voice pass used speaker-embedding-only cloning. That preserved some voice tone, but it allowed the model to drift toward a default English accent.

The improved pass uses:

- reference audio,
- matching reference transcript,
- ICL voice-clone mode,
- `Auto` language mode,
- section-by-section rendering.

That gives the model both the sound of the speaker and the spoken words that correspond to the reference audio. This is what improved accent preservation.

## Pipeline Position

```text
lecture_ready_transcript.md
  -> voice generation
  -> section WAV chunks
  -> stitched WAV
  -> compressed MP3
  -> final assembly
```

Voice generation should not run before the lecture script is stable. If the script changes, the audio must be regenerated.

## Inputs

Required:

- final lecture script: `workspace/runs/<run_id>/script/lecture_ready_transcript.md`
- reference voice WAV: clean 20-30 second sample, mono 24 kHz
- reference transcript: exact text spoken in the reference WAV

Optional:

- output format preferences,
- speed target,
- emotion/style target,
- section split policy,
- subtitle timing plan.

## Outputs

Current outputs:

- final WAV,
- final MP3,
- per-section WAV chunks.

The per-section chunks are important because they let us replace one weak section without regenerating the entire lecture.

## Current Generation Settings

The current generator uses:

- model: `Qwen3-TTS-12Hz-0.6B-Base`
- clone mode: ICL reference audio + exact reference text
- language: `Auto`
- output sample rate: 24 kHz
- output layout: mono
- chunking: one audio chunk per lecture section
- stitch gap: 0.35 seconds

## Quality Knobs

These are the controls to revisit only when the voice component is opened again:

- reference clip quality,
- reference clip length,
- exactness of reference transcript,
- language mode,
- generation temperature,
- top-p/top-k sampling,
- section length,
- pause duration between chunks,
- post-processing loudness normalization,
- speaking speed adjustment,
- emotion/style prompt if supported by a future model.

## Known Failure Modes

Accent drift:

- usually caused by speaker-embedding-only mode,
- weak or mismatched reference transcript,
- reference audio not matching the target speaking language.

Speed mismatch:

- caused by model pacing or long text chunks,
- can be handled by shorter chunks or post-processing time adjustment.

Emotion too flat:

- current baseline is lecture-clear, not emotionally directed,
- future improvement may need a model or prompt path that supports style control.

Pronunciation errors:

- likely with acronyms such as URDF, RViz, Gazebo, ROS 2,
- can be improved by script normalization before TTS.

## Pipeline Voice Preparation

The pipeline now writes `audio/narration_manifest.json` from the `voice` stage. When `timeline/lecture_edit_plan.json` exists, the manifest is block-oriented: every edit block maps to `audio/blocks/block_*.txt` and, after synthesis, `audio/blocks/block_*.wav`. A full pipeline run creates the manifest automatically; for an existing run you can refresh it with:

```bash
screen-instructor voice \
  --run-id <run_id> \
  --voice-ref-audio data/inputs/voice_refs/my_voice.wav \
  --voice-ref-text data/inputs/voice_refs/my_voice.txt
```

The stage does not run expensive TTS by default; it prepares inspectable inputs first so weak script chunks can be fixed before synthesis. With `--generate-voice`, it still creates `audio/narration.wav` as a stitched review/backcompat file, but v2 assembly uses the per-block WAV files. If those block WAVs are missing, `assemble` falls back to the legacy source-video path until voice generation is complete.

## Reproduce Current Baseline

From the repo root:

```bash
voice_cloning/qwen3_tts_local/.venv/bin/python \
  voice_cloning/qwen3_tts_local/generate_lecture_voice.py \
  --script workspace/runs/sample_video_a/script/lecture_ready_transcript.md \
  --output-dir workspace/runs/sample_video_a/audio \
  --chunks-dir workspace/runs/sample_video_a/audio/lecture_ready_voice_chunks \
  --final-wav workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.wav \
  --ref-audio voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav \
  --ref-text voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt \
  --language Auto
```

The script reads:

- `workspace/runs/sample_video_a/script/lecture_ready_transcript.md`
- `voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.wav`
- `voice_cloning/qwen3_tts_local/refs/luqman_dataset_20s.txt`

It writes:

- `workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.wav`
- `workspace/runs/sample_video_a/audio/lecture_ready_voice_chunks/section_*.wav`

Then create the MP3:

```bash
ffmpeg -y \
  -i workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.wav \
  -codec:a libmp3lame \
  -b:a 128k \
  workspace/runs/sample_video_a/audio/lecture_ready_voice_clone.mp3
```

## Current Decision

The voice synthesis baseline remains stable, while the pipeline now prepares voice inputs in a run-scoped manifest. The next voice work should focus on:

- loudness normalization and silence trimming,
- audio QA metrics per generated chunk,
- richer per-block pacing controls for the edit-plan renderer.
