# Review Workflow

This repository includes a lightweight manual QA path instead of a heavy UI for V1.

## Suggested Review Loop

1. Run the full pipeline on a sample video.
2. Open the generated artifacts in `workspace/runs/<run_id>/`.
3. Inspect:
   - `segments.json`
   - `frame_manifest.jsonl`
   - `ocr_blocks.jsonl`
   - `events.jsonl`
   - `objective_timeline.md`
   - `final_teaching_transcript.md`
4. Use the optional `screen-instructor review --run-id <run_id>` command to render an HTML review page.

## Reviewer Questions

- Did the sampled frames cover the important visible changes?
- Were editor, terminal, RViz, and Gazebo transitions captured?
- Is the transcript grounded in visible evidence?
- Are beginner explanations added at the right moments?
