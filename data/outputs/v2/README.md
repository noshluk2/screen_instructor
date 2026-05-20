# v2 Output Area

v2 is reserved for the next milestone:

```text
Timeline-Directed Lecture Reconstruction
```

This version should produce lectures from a real edit plan rather than combining one narration file with one source video.

## Intended v2 Output Shape

```text
data/outputs/v2/
  README.md
  ARCHITECTURE.md
  runs/
    <run_id>/
      timeline/
        lecture_edit_plan.json
      audio/
        blocks/
      visuals/
      render/
        final_lecture.mp4
        render_manifest.json
      reports/
        timing_qa.json
```

Generated run artifacts are ignored by Git; architecture notes stay tracked.

