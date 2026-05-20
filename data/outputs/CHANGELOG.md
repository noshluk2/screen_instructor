# Output Changelog

## 2026-05-20 - v1 Baseline Snapshot

Created `data/outputs/v1/` and copied the current generated run artifacts from `workspace/runs/` into:

```text
data/outputs/v1/runs/
  sample_video_a/
  video_b/
```

The main rendered v1 lecture currently available is:

```text
data/outputs/v1/runs/video_b/render/final_lecture.mp4
```

### v1 Architecture

v1 is a useful scaffold, but its final render path is still mostly:

```text
source screen recording + one generated narration audio file = final lecture
```

The pipeline already produces richer planning artifacts:

- `timeline/concept_requests.jsonl`
- `timeline/lecture_plan.json`
- `timeline/lecture_timeline.jsonl`
- `script/lecture_script.md`
- `audio/narration.wav`
- `render/final_lecture.mp4`

However, the final assembly stage does not yet consume the teaching plan as a real edit timeline. It selects a single narration track, muxes it with the source video, and if generated audio is longer than the original video, pads the end of the video. Concept pauses, visual inserts, and source resume points are not yet rendered as directed lecture edits.

### Known v1 Limitations

- Final output is bound too tightly to the original source video timeline.
- Concept explanations are mixed into broader narration instead of becoming separate pause/visual blocks.
- `video_control_timeline` exists as a plan artifact but is not the source of truth for rendering.
- Generated narration is treated as one full-track audio file.
- No deterministic visual explainer surfaces are inserted into the final video.
- QA does not yet verify block-level audio, planned pauses, visual assets, or output-time subtitles.

## v1 -> v2 Target

The next milestone is:

```text
Timeline-Directed Lecture Reconstruction
```

The target architecture should become:

```text
screen recording
+ evidence artifacts
+ concept requests
+ global lesson map
+ teaching plan
+ lecture edit plan
+ per-block narration
+ visual inserts
= newly directed lecture video
```

### Planned v2 Technical Changes

- Add `timeline/lecture_edit_plan.json` as the final render contract.
- Generate narration per block under `audio/blocks/` instead of relying only on `audio/narration.wav`.
- Split script output into walkthrough blocks, concept insert blocks, visual explainer blocks, and summary blocks.
- Add deterministic visual templates under a visuals layer for URDF concepts such as links, joints, coordinate frames, visual/collision geometry, and joint limits.
- Update assembly so it renders source clips, pause/freeze sections, visual explainers, and resumed source clips from the edit plan.
- Add a lesson-map stage before segment-level scripting.
- Improve segmentation toward semantic teaching events, not only scene/time windows.
- Use original lecture audio as evidence through transcription/alignment, not necessarily as final output.
- Add timing QA before final rendering.

### v2 Acceptance Criteria

- Every planned concept insert appears in `lecture_edit_plan.json`.
- Every edit-plan block has a deterministic output duration.
- Every concept insert has a visual surface or an explicit hold-frame fallback.
- Every narration block has a matching text file and audio file.
- Final output duration equals the sum of all edit-plan block durations within a small tolerance.
- Video padding happens only at planned pause/insert points, not as unstructured end padding.
- Subtitles are aligned to output time, not source time.

## 2026-05-20 - v2 EDL MVP Implementation

Implemented the first v2 slice in the runnable pipeline:

- `script` now writes `timeline/lecture_edit_plan.json`, separates concept inserts from walkthrough narration, and writes block text under `audio/blocks/`.
- Deterministic URDF visual explainer assets are generated under `visuals/` as SVG and PNG files.
- `voice` now prefers edit-plan blocks, maps each block to `audio/blocks/block_*.wav`, and keeps `audio/narration.wav` as a stitched review/backcompat artifact.
- `assemble` now renders from the edit plan when all block WAVs exist, including planned pause/visual blocks and per-block video holds.
- When block WAVs are not ready, `assemble` preserves the v1 fallback path and records that edit-plan rendering is pending.
- `reports/timing_qa.json` now tracks concept coverage, block durations, missing audio, missing visuals, and rendered duration checks.
