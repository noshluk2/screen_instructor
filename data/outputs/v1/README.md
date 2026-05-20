# v1 Output Snapshot

This folder freezes the current lecture output state before v2 work begins.

## Snapshot Source

Copied from:

```text
workspace/runs/
```

Copied to:

```text
data/outputs/v1/runs/
```

Snapshot date: 2026-05-20.

## Included Runs

```text
data/outputs/v1/runs/sample_video_a/
data/outputs/v1/runs/video_b/
```

## Main Rendered Output

```text
data/outputs/v1/runs/video_b/render/final_lecture.mp4
```

## Important v1 Artifacts

```text
data/outputs/v1/runs/video_b/manifest.json
data/outputs/v1/runs/video_b/timeline/lecture_plan.json
data/outputs/v1/runs/video_b/timeline/concept_requests.jsonl
data/outputs/v1/runs/video_b/script/lecture_script.md
data/outputs/v1/runs/video_b/audio/narration.wav
data/outputs/v1/runs/video_b/render/render_manifest.json
```

## Baseline Behavior

v1 validates that the repo can process an old screen recording into structured artifacts and render a final video. The main missing product behavior is timeline-directed reconstruction: v1 does not yet pause at concept moments, insert diagrams, render explainer surfaces, or resume the source video according to a block-level edit decision list.

