# v2 Architecture: Timeline-Directed Lecture Reconstruction

## Goal

v2 should turn an old lecture recording into a newly directed lecture. The final video should follow the teaching plan, not the original recording duration.

## Pipeline Shape

```text
1. Ingest video and source files
2. Normalize media and extract original audio
3. Transcribe and align original audio as evidence
4. Segment by semantic teaching events
5. Extract OCR, visual observations, terminal/code/ROS evidence
6. Build a global lesson map
7. Detect missing concepts
8. Create a teaching plan
9. Create lecture_edit_plan.json
10. Generate visual explainer assets
11. Generate narration per edit block
12. Measure audio durations and reconcile block timing
13. Render source clips, pause inserts, visuals, and resumed clips
14. Concatenate final lecture
15. Run timing and quality QA
```

## Key Artifact

`timeline/lecture_edit_plan.json` should become the final source of truth for assembly.

Example block shape:

```json
{
  "block_id": "block_0005",
  "block_type": "concept_insert",
  "source_time": 42.2,
  "source_start": null,
  "source_end": null,
  "output_duration_sec": 18.5,
  "hold_frame_id": "frame_00023",
  "visual_asset_path": "visuals/link_joint_diagram.svg",
  "narration_text_path": "audio/blocks/block_0005.txt",
  "narration_audio_path": "audio/blocks/block_0005.wav",
  "resume_source_time": 42.2
}
```

## Block Types

- `walkthrough`: play source video while narrating the visible action.
- `concept_insert`: pause the source video, hold a frame, show a visual surface, and explain a concept.
- `visual_explainer`: render a standalone diagram or slide-like surface.
- `checkpoint`: briefly summarize what was completed before moving on.

## Assembly Contract

Assembly should:

- consume `lecture_edit_plan.json`
- render every block independently
- concatenate blocks in output order
- align subtitles to output time
- write a render manifest with source/input mappings
- fail QA if required block assets are missing

## v2 First Implementation Order

1. Add lecture edit plan generation. Done in the EDL MVP.
2. Generate per-block narration files. Done for block text and voice-stage WAV mapping.
3. Render edit-plan blocks in assembly. Done when all block WAVs are present.
4. Add deterministic visual templates for URDF concepts. Done for the first template set.
5. Add timing QA. Done as `reports/timing_qa.json`.
