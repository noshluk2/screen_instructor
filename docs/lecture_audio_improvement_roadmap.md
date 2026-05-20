# Lecture Audio Improvement Roadmap

These are the next ten improvements in ascending component order. The goal is better lecture audio from old recordings: stronger evidence, explicit concept explanations, voice-ready scripts, and section-level voice generation artifacts that can be reviewed and regenerated independently.

1. Component 02 - Original Audio Normalization
   Extract and profile the old lecture audio separately from the video. Keep duration, loudness, silence, and speech-presence metadata so later components can decide where narration should replace, summarize, or extend the original lecture.

2. Component 03 - Lecture-Aware Segmentation
   Split recordings around pauses, screen changes, terminal bursts, slide/code transitions, and long silent sections. Better segments make the generated voice feel intentional instead of a continuous flat rewrite.

3. Component 04 - Adaptive Evidence Sampling
   Sample more densely around edits, command output, and simulator motion, then sample sparsely during static sections. This improves what the script can safely explain.

4. Component 05 - OCR And Region Confidence Review
   Keep focused OCR for editor, terminal, sidebars, and simulator panels with confidence and crop artifacts. Low-confidence text should be visible in component logs instead of silently becoming bad narration.

5. Component 06 - Video-Only Context Recovery
   Recover context from visible editor text, terminal output, tabs, simulator panels, browser pages, and source audio only. External workspace files, terminal logs, and ROS artifacts remain debug-only and must not be required for default runs.

6. Component 09 - Evidence Graph Memory
   Track files, commands, robot parts, ROS tools, and concepts that have already appeared. This prevents repeated explanations and lets later audio refer back naturally.

7. Component 10 - Concept Detector
   Detect hidden beginner concepts used by the old lecture, such as URDF, links, joints, coordinate frames, RViz, Gazebo, ROS graph communication, and planning heuristics. This has now started with `timeline/concept_requests.jsonl`.

8. Components 11-12 - Lecture And Video Control Plan
   Decide where to explain concepts inline, where to pause before a concept, and how the video should resume. This has now started with `timeline/lecture_plan.json` and a `video_control_timeline`.

9. Components 13-14 - Voice-Ready Script And Concept Explanations
   Generate narration that introduces missing concepts before the visible action and writes a clean TTS transcript. This has now started with `script/lecture_ready_transcript.md`, enriched teaching notes, and concept-aware script chunks.

10. Components 17-18 - Section-Level Voice Preparation And Lecture Assembly
    Prepare per-block voice text, pronunciation replacements, reference-voice checks, and a reproducible generation command before expensive synthesis. Then render the edit plan when block audio is complete, or fall back to generated narration, original lecture audio, or video-only output when block audio is absent. This has now started with `timeline/lecture_edit_plan.json`, `audio/blocks/*.txt`, `audio/narration_manifest.json`, `reports/timing_qa.json`, `render/render_manifest.json`, and `render/final_lecture.mp4`.

## Implemented In This Slice

- Component manifest, component summary, per-component logs, and JSONL trace output under `workspace/runs/<run_id>/components/`.
- New `concepts` stage for concept explanation requests.
- New `plan` stage for lecture sections and video control actions.
- Enhanced `script` stage that includes concept explanations and writes a voice-ready transcript.
- New `voice` stage that prepares edit-plan block audio inputs and a narration manifest without forcing heavy local synthesis during every pipeline run.
- New `assemble` stage that exports an edit-plan lecture when block WAVs are ready, while preserving generated-audio, original-audio, and silent-video fallback cases.
- Default `run` is now video-only; source extraction stages are debug-only and no longer run in the normal pipeline.
- Media, source-audio, OCR-quality, and stage-cache manifests are now part of the run contract.
