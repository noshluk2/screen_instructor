# Screen Instructor Component Pipeline

This document describes the system as a set of components that convert one screen recording into a complete lecture. The goal is to make every major quality lever explicit: if the script is weak, improve the script components; if the timing is weak, improve the video controller; if the voice is wrong, improve the voice-generation component without disturbing the rest of the pipeline.

## Design Principle

The default product input is only a screen recording, but the output is not a transcript of pixels. The output is a lecture. That means the system must infer visible actions, recover technical context, detect hidden concepts, decide where the video should pause, explain concepts away from the recording when needed, and then return to the original timeline.

Each component should:

- read explicit input artifacts,
- write explicit output artifacts,
- expose quality controls,
- keep enough evidence for review,
- be replaceable without rewriting the whole pipeline.

## Ordered Components

```text
01 input intake
02 media normalization
03 timeline segmentation
04 adaptive sampling
05 region and OCR extraction
06 source and context extraction
07 screen state classifier
08 change and event detector
09 evidence graph
10 concept detector
11 lecture planner
12 video controller planner
13 script generator
14 concept explainer
15 visual explainer surface
16 review and quality scoring
17 voice generation
18 assembly and export
```

## 01. Input Intake

Purpose: accept the screen recording.

Primary input:

- screen recording file.

Developer/debug-only inputs may still be used by source extraction stages, but they are not part of the normal `run` workflow.

Output artifacts:

- `manifest.json`,
- run ID,
- basic metadata.

Quality controls:

- reject unreadable videos,
- reject unreadable or non-video files,
- keep the video fingerprint in the manifest for cache reuse.

## 02. Media Normalization

Purpose: make the video usable for the rest of the pipeline.

Responsibilities:

- inspect duration, resolution, FPS, and audio presence,
- normalize access through `ffmpeg`/`ffprobe`,
- extract source audio when present and write explicit missing-audio metadata when absent,
- create run-scoped directories.

Output artifacts:

- `media/media_manifest.json`,
- `audio/source_audio_manifest.json`,
- extracted source audio when available,
- run workspace structure.

## 03. Timeline Segmentation

Purpose: break the recording into meaningful regions before reasoning.

Signals:

- screen changes,
- editor changes,
- terminal bursts,
- menu/dialog appearances,
- RViz/Gazebo motion,
- long static pauses.

Output artifacts:

- `segments.json`,
- segment thumbnails or representative frames.

Quality controls:

- minimum/maximum segment duration,
- dense segmentation around code edits,
- merge repeated static frames.

## 04. Adaptive Sampling

Purpose: choose the right frames and clips for each segment.

Sampling policy:

- static editor: sparse frames,
- active typing: denser frames,
- terminal output: frames around output changes,
- simulator motion: short clips plus keyframes,
- menus/dialogs: high-confidence keyframes.

Output artifacts:

- `frame_manifest.jsonl`,
- extracted frames,
- optional crops and clips.

## 05. Region And OCR Extraction

Purpose: recover exact visible text and screen layout.

Regions:

- editor,
- terminal,
- sidebar/file tree,
- tab bar,
- command palette,
- browser/docs area,
- RViz panels,
- Gazebo viewport.

Output artifacts:

- `regions.jsonl`,
- `ocr_blocks.jsonl`,
- region crops.

Quality controls:

- use focused OCR on editor and terminal regions,
- preserve OCR confidence,
- keep raw crops for manual review.

## 06. Video-Only Context Extraction

Purpose: add context from evidence visible in the screen recording. Developer/debug source extraction remains available separately, but default runs must not depend on external files.

Sources:

- visible OCR text,
- visible terminal output,
- visible editor files and tabs,
- visible RViz/Gazebo panels,
- visible browser/docs/slides.

Output artifacts:

- video-derived context attached to timeline events,
- optional debug `sources/*` artifacts only when debug source stages are run explicitly.

Quality controls:

- never require external source files in the default path,
- mark uncertain visible evidence instead of inventing hidden context.

## 07. Screen State Classifier

Purpose: identify what kind of screen is active.

Examples:

- code editor,
- terminal,
- RViz,
- Gazebo,
- browser/docs,
- mixed desktop,
- face-camera intro.

Output artifacts:

- `frame_labels.jsonl`.

Why it matters:

- face-camera intro should not be narrated as screen evidence,
- code editor sections need code-oriented explanation,
- simulator sections need motion and validation explanation.

## 08. Change And Event Detector

Purpose: convert frame differences into meaningful tutorial events.

Examples:

- file opened,
- URDF tag added,
- terminal command run,
- simulator state changed,
- active screen changed,
- preview command selected.

Output artifacts:

- `changes.jsonl`,
- `events.jsonl`.

Quality controls:

- group low-level frame changes into semantic events,
- keep timestamps,
- keep confidence and evidence references.

## 09. Evidence Graph

Purpose: keep long-range memory for the whole lecture.

Responsibilities:

- connect events to concepts,
- track objects such as files, functions, links, joints, and commands,
- remember what has already been explained,
- prevent repeated or contradictory narration.

Output artifacts:

- `context_graph.json`,
- `reports/graph_state_snapshot.json`.

## 10. Concept Detector

Purpose: detect when a hidden concept must be explained before the video continues.

Examples:

- the video adds a URDF `joint`, but the viewer does not yet know links and joints,
- the instructor changes `origin xyz/rpy`, but coordinate frames have not been explained,
- the tutorial uses ROS actions, but only services have been introduced.

Output artifact:

- concept explanation requests attached to timeline positions.

Quality controls:

- beginner audience model,
- "already explained" memory,
- confidence threshold for pausing the video.

## 11. Lecture Planner

Purpose: decide the teaching order.

The planner should answer:

- what must be explained before this visible change,
- what can be explained while the video plays,
- where should the video pause,
- where should an external concept explanation be inserted,
- what should be summarized at the end.

Output artifact:

- lecture plan with sections, concepts, timestamps, and pacing.

## 12. Video Controller Planner

Purpose: turn the lecture plan into playback instructions.

Possible actions:

- play from timestamp A to B,
- pause at timestamp B,
- hold on a keyframe,
- switch to concept explainer surface,
- return to video,
- resume playback.

Output artifact:

- video control timeline.

Example:

```json
{
  "at": "00:03:00",
  "action": "pause",
  "reason": "explain parent/child joint relationship before continuing"
}
```

## 13. Script Generator

Purpose: produce the spoken lecture script.

Responsibilities:

- write natural human lecture narration,
- explain concepts before edits when needed,
- avoid narrating face-camera presence,
- avoid raw OCR/system evidence language,
- stay grounded in visible and source evidence,
- coordinate with the video controller plan.

Output artifacts:

- `script/lecture_script.md`,
- `script/lecture_ready_transcript.md`,
- `script/subtitles.srt` when needed.

Quality controls:

- audience level,
- detail level,
- pacing,
- concept coverage,
- no unexplained technical terms.

## 14. Concept Explainer

Purpose: provide inserted explanations that are not simply narration over the original recording.

Inputs:

- concept request,
- relevant evidence,
- audience level,
- known prior concepts.

Outputs:

- concept explanation script,
- optional diagram plan,
- optional examples or analogies,
- return point into the main video.

Example:

- pause before `origin xyz/rpy`,
- explain coordinate frames,
- show a small diagram,
- return to the URDF edit.

## 15. Visual Explainer Surface

Purpose: show temporary teaching visuals while the original screen recording is paused.

Possible surfaces:

- simple whiteboard,
- X-ray style overlay,
- diagram canvas,
- code-focused zoom panel,
- coordinate-frame drawing,
- timeline callout.

This component should be controlled by the concept explainer, not hard-coded into the video processing stage.

## 16. Review And Quality Scoring

Purpose: catch weak lectures before final rendering.

Checks:

- are all important edits explained,
- did the script invent anything unsupported,
- are hidden concepts introduced before use,
- are video pauses placed correctly,
- does narration fit the intended audience,
- are there repeated explanations,
- are output artifacts complete.

Output artifacts:

- `quality_report.json`,
- review HTML or Markdown.

## 17. Voice Generation

Purpose: convert the final lecture script into audio in the instructor's voice.

This is intentionally late in the pipeline. Voice generation should not happen until the script and timing plan are stable.

Current baseline:

- Qwen3-TTS local voice clone,
- 20-second reference audio extracted from the instructor sample,
- matching reference transcript,
- ICL voice-clone mode,
- `Auto` language mode,
- section-by-section generation,
- final WAV/MP3 assembly.

Detailed documentation: [components/voice_generation.md](components/voice_generation.md).

## 18. Assembly And Export

Purpose: combine the screen recording, generated lecture audio when available, original lecture audio when generated audio is absent, visual explainer inserts, subtitles, and metadata.

Outputs:

- selected audio strategy,
- edit-plan render strategy when block audio is complete,
- final audio when available,
- final narrated or video-only lecture,
- subtitles,
- chapter markers,
- review package,
- source evidence bundle.

Important behavior:

- `timeline/lecture_edit_plan.json` wins when all `audio/blocks/*.wav` files exist,
- walkthrough blocks may hold their final frame inside that block when narration is longer than the source clip,
- concept insert blocks render deterministic visual surfaces or hold-frame fallbacks,
- legacy generated narration still uses `audio/narration.wav` when block audio is not ready,
- original source-video audio is preserved when generated narration is absent and the source has audio,
- video-only output is valid when neither generated nor source audio exists.

## Development Strategy

Build and improve one component at a time.

Recommended improvement order:

1. strengthen evidence extraction,
2. improve event grouping,
3. improve concept detection,
4. improve lecture planning,
5. improve script generation,
6. improve video controller planning,
7. add visual explainer surfaces,
8. keep the current voice-generation baseline stable,
9. add final assembly.

## Component Contracts

Every component should eventually have:

- input schema,
- output schema,
- quality knobs,
- logs,
- test cases,
- golden examples,
- failure modes,
- review artifact.
