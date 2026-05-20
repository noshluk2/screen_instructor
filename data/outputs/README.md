# Versioned Lecture Outputs

This directory is the handoff point for lecture output versions.

- `v1/` contains the current baseline output snapshot copied from `workspace/runs/`.
- `v2/` is reserved for the next architecture: timeline-directed lecture reconstruction.
- `CHANGELOG.md` records the technical movement from one version to the next.

Large generated artifacts under each version are intentionally ignored by Git. The lightweight `README.md`, `CHANGELOG.md`, and architecture notes are tracked so the project history stays readable without committing media files.

## Current Layout

```text
data/outputs/
  CHANGELOG.md
  README.md
  v1/
    README.md
    runs/
      sample_video_a/
      video_b/
  v2/
    README.md
    ARCHITECTURE.md
```

## Version Policy

Each output version should document:

- source/input material used for the run
- final rendered output locations
- important intermediate artifacts
- pipeline architecture used
- known limitations
- changes required for the next version

