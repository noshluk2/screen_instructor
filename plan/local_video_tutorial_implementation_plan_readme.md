# Implementation Plan README
## Local Visual Tutorial Transcription System
### For silent screen recordings of code + RViz + Gazebo

This file turns the earlier stack and architecture into a buildable execution plan.

---

## 1. Goal

Build a **fully local pipeline** that takes one screen recording of:

- algorithm writing,
- terminal usage,
- RViz visualization,
- Gazebo output,

and produces:

- a timestamped evidence transcript,
- a fluent beginner-friendly teaching transcript,
- extracted OCR/code/terminal artifacts,
- important screenshots,
- chaptered timeline,
- testable intermediate outputs.

This plan is optimized for:

- **RTX 5060 16GB VRAM**
- **16GB system RAM**
- high quality over speed
- offline/local execution

---

## 2. Final deliverables of the system

For one input video, the system should produce:

### A. Evidence transcript
A factual, timestamped log of what was visible and what changed.

Example:
- `00:42-01:03` editor shows A* node structure being added
- `03:10-03:35` terminal runs build command
- `05:12-05:40` RViz displays path markers
- `06:00-06:25` Gazebo shows robot motion

### B. Teaching transcript
A polished explanation that a non-robotics reader can follow.

### C. Chapter summary
A sectioned breakdown of the tutorial.

### D. Artifacts
- OCR text
- region crops
- timeline JSON
- event graph JSON
- screenshots
- clip snippets for review

---

## 3. Recommended implementation order

Do **not** build the full system at once.

Build in this order:

1. video ingest and frame extraction
2. segmentation and timeline building
3. OCR pipeline
4. screen-type classification
5. event detection
6. multimodal explanation
7. context memory graph
8. transcript generation
9. testing harness
10. refinement / quality scoring

---

## 4. Project folder structure

```text
visual-tutorial-transcriber/
├── README.md
├── requirements.txt
├── configs/
│   ├── app.yaml
│   ├── sampling.yaml
│   ├── ocr.yaml
│   ├── vlm.yaml
│   └── testing.yaml
├── data/
│   ├── inputs/
│   ├── intermediate/
│   ├── outputs/
│   └── test_videos/
├── models/
│   ├── paddleocr/
│   ├── qwen2_5_vl/
│   ├── faster_whisper/
│   └── optional/
├── src/
│   ├── ingest/
│   ├── segmentation/
│   ├── sampling/
│   ├── ocr/
│   ├── classification/
│   ├── events/
│   ├── memory/
│   ├── narration/
│   ├── evaluation/
│   └── utils/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── golden_cases/
│   └── fixtures/
├── notebooks/
└── docs/
    ├── schemas/
    ├── prompts/
    └── examples/
```

---

## 5. System layers to build

## Layer 1 — Ingest

### Input
- one local mp4 / mkv / mov screen recording

### Processing
- inspect metadata
- normalize fps if needed
- extract base timeline data
- compute duration, resolution, frame count

### Output
- normalized video metadata JSON
- source manifest

### Test pass
- file opens
- metadata extracted
- duration and resolution are valid
- output manifest written

### Failure examples
- corrupted file
- unsupported codec
- zero-length video

---

## Layer 2 — Segmentation

### Input
- normalized video file

### Processing
- detect scene/window/layout changes
- detect motion bursts
- detect terminal-output bursts
- detect likely edit regions

### Output
- `segments.json`
- segment thumbnails

### Segment schema
```json
{
  "segment_id": "seg_0012",
  "t_start": 62.14,
  "t_end": 88.40,
  "reason": "editor_to_terminal_switch",
  "confidence": 0.87
}
```

### Test pass
- all segments are ordered
- no negative duration
- segment coverage is reasonable
- thumbnails exist for sampled segments

### What to validate manually
- editor -> terminal switch was detected
- terminal -> RViz switch was detected
- RViz -> Gazebo switch was detected

---

## Layer 3 — Adaptive frame sampling

### Input
- video file
- `segments.json`

### Processing
Use three modes:
- sparse sampling for static moments
- dense sampling for code edits
- burst sampling for motion visualization

### Output
- extracted frames
- frame manifest with timestamps
- frame-to-segment mapping

### Test pass
- each segment has at least one representative frame
- code-edit segments have denser frame coverage
- motion-heavy segments have clip windows or denser sampling

### Key test question
Did the sampler miss the moment where the important code visibly changed?

---

## Layer 4 — Region detection and cropping

### Input
- sampled frames

### Processing
Detect regions such as:
- editor pane
- terminal pane
- RViz canvas
- Gazebo canvas
- tab bar
- sidebar/file tree

### Output
- crop boxes JSON
- cropped images

### Test pass
- at least one major region detected in each frame
- region coordinates stay inside image bounds
- editor and terminal are not confused in major cases

### Manual review
Open 20 random frames and confirm crop quality.

---

## Layer 5 — OCR extraction

### Input
- region crops

### Processing
- run OCR on text-heavy crops
- merge lines
- score confidence
- store timestamped OCR blocks

### Output
- `ocr_blocks.jsonl`

### OCR block schema
```json
{
  "frame_id": "frame_01820",
  "segment_id": "seg_0012",
  "region_type": "terminal",
  "timestamp": 73.28,
  "text": "ros2 launch planner demo.launch.py",
  "confidence": 0.93
}
```

### Test pass
- OCR returns non-empty text on text-visible frames
- code symbols are preserved reasonably
- terminal commands are readable
- filenames and tabs are captured in many cases

### Important testing rule
Do not judge OCR only on “any text extracted”.
Judge on:
- command correctness
- file name correctness
- function name correctness
- error line readability

---

## Layer 6 — Screen-type classification

### Input
- frame image
- OCR blocks
- crop metadata

### Processing
Classify frames into:
- code_editor
- terminal
- rviz
- gazebo
- browser_docs
- mixed_desktop

### Output
- `frame_labels.jsonl`

### Test pass
- dominant view correctly labeled in most cases
- RViz and Gazebo are distinguishable
- editor vs terminal confusion is low

### Acceptance threshold
- 90%+ on curated golden test set for major screen types

---

## Layer 7 — Change detection

### Input
- adjacent labeled frames
- OCR text
- crop regions

### Processing
Detect:
- new code lines
- changed terminal output
- window switch
- visualization state change
- robot motion onset
- path appearance

### Output
- `changes.jsonl`

### Change schema
```json
{
  "change_id": "chg_0044",
  "from_frame": "frame_01820",
  "to_frame": "frame_01829",
  "timestamp_start": 73.28,
  "timestamp_end": 74.10,
  "change_type": "terminal_output_update",
  "summary": "build output increased by 11 lines"
}
```

### Test pass
- clear changes are detected
- duplicated unchanged frames do not flood the event log
- important transitions are retained

---

## Layer 8 — Event builder

### Input
- segments
- OCR
- labels
- changes

### Processing
Convert low-level evidence into semantic events.

Examples:
- opened file
- added heuristic function
- executed build
- launched RViz
- path appeared
- launched Gazebo
- robot started moving

### Output
- `events.jsonl`

### Event schema
```json
{
  "event_id": "evt_0071",
  "t_start": 300.10,
  "t_end": 326.55,
  "screen_type": "code_editor",
  "event_type": "algorithm_implementation",
  "title": "Added A* heuristic logic",
  "evidence": [
    "function name detected in OCR",
    "editor region changed",
    "file tab remained stable"
  ],
  "confidence": 0.84
}
```

### Test pass
- events are more meaningful than raw changes
- event titles are human-readable
- events can be manually traced back to frames

---

## Layer 9 — Context memory graph

### Input
- event stream

### Processing
Maintain persistent state:
- current file
- current function/class
- current algorithm stage
- current execution stage
- current visualization stage
- latest successful/failed run
- relationship between code and simulator output

### Output
- `context_graph.json`
- retrieval index

### Test pass
- later RViz event can link to earlier code implementation event
- Gazebo validation can link to prior run event
- state changes remain temporally consistent

### Example state
```json
{
  "current_algorithm": "A*",
  "current_stage": "visual_validation",
  "active_file": "planner.cpp",
  "latest_run_status": "success",
  "linked_visualization": "rviz_path_visible"
}
```

---

## Layer 10 — First-pass objective narration

### Input
- events
- graph
- OCR evidence

### Processing
Write conservative narration:
- what is visible
- what changed
- what likely happened
- avoid deep interpretation unless strongly supported

### Output
- `objective_timeline.md`

### Test pass
- no major hallucinations
- every paragraph traceable to evidence
- timestamps remain correct

---

## Layer 11 — Second-pass conceptual explanation

### Input
- objective narration
- context graph

### Processing
Rewrite with teaching meaning:
- what this segment contributes
- why the code/view matters
- how RViz/Gazebo connect to the algorithm

### Output
- `conceptual_timeline.md`

### Test pass
- explanation is smoother
- paragraphs are coherent across segments
- terminology is understandable

---

## Layer 12 — Final beginner-friendly transcript

### Input
- conceptual narration
- glossary of robotics/software terms
- chapter boundaries

### Processing
Rewrite for a beginner:
- explain terms like RViz, Gazebo, node, heuristic, path
- add transitions between sections
- reduce jargon
- keep timestamps or chapter markers

### Output
- `final_teaching_transcript.md`

### Test pass
- a non-robotics reader can follow the flow
- the explanation reads as one document
- no abrupt jumps in context

---

## 6. Dedicated tested system

This section defines the **testing architecture**, not just the production architecture.

The tested system should validate **every layer independently** and also validate the whole chain end-to-end.

## 6.1 Test input packs

Create at least these test packs:

### Pack A — Code only
Short screen recording of editor + terminal only.

### Pack B — Code + terminal + RViz
Includes algorithm writing and path visualization.

### Pack C — Code + terminal + Gazebo
Includes algorithm run and motion output.

### Pack D — Full mixed recording
Editor + terminal + RViz + Gazebo in one session.

### Pack E — Difficult case
Small text, fast switching, dark theme, terminal flood, fast mouse movement.

---

## 6.2 Test outputs to require

For each test video, the system must output:

- video manifest
- segments
- sampled frames
- region crops
- OCR JSONL
- labels JSONL
- changes JSONL
- events JSONL
- context graph
- objective narration
- conceptual narration
- final teaching transcript

If any stage fails, the pipeline should mark the run as failed or partial.

---

## 6.3 Pass/fail matrix

### Stage-by-stage pass rules

#### Ingest
Pass if:
- file loads
- metadata valid
- output manifest exists

#### Segmentation
Pass if:
- segment ordering valid
- coverage above configured threshold
- major screen switches detected in test cases

#### Sampling
Pass if:
- key moments represented
- no empty segment

#### Cropping
Pass if:
- region extraction valid on golden samples

#### OCR
Pass if:
- command/function/file names meet minimum accuracy on golden samples

#### Classification
Pass if:
- screen type accuracy threshold is met

#### Change detection
Pass if:
- important changes are found
- duplicate idle frames not over-reported

#### Event builder
Pass if:
- event coverage matches golden annotations reasonably

#### Context graph
Pass if:
- later events link correctly to earlier causal context

#### Final transcript
Pass if:
- output exists
- chapter flow is coherent
- terminology simplification works
- timestamps are consistent

---

## 6.4 Golden annotation system

For 5 to 10 short videos, manually create a golden reference file:

```json
{
  "video_id": "golden_astar_01",
  "expected_events": [
    "opened planner file",
    "added heuristic function",
    "ran build command",
    "opened RViz",
    "path became visible"
  ],
  "expected_screen_types": [
    "code_editor",
    "terminal",
    "rviz"
  ],
  "important_timestamps": [12.2, 44.8, 71.4]
}
```

Use this for regression testing.

---

## 6.5 Review UI / manual QA layer

Build a lightweight review interface or notebook that shows:

- video timeline
- sampled keyframes
- OCR text
- event list
- generated narration next to evidence

Manual reviewers should be able to say:
- correct
- partially correct
- wrong
- missing important context

This is essential for improving quality.

---

## 7. Milestones

## Milestone 1 — Base ingest pipeline
### Scope
- video input
- metadata extraction
- frame extraction
- basic segmentation

### Output
- manifest
- frames
- segments

### Done when
- 3 test videos run end-to-end through ingest successfully

---

## Milestone 2 — OCR and screen labeling
### Scope
- crop detection
- OCR
- screen-type classification

### Output
- OCR JSONL
- frame labels

### Done when
- editor/terminal/RViz/Gazebo labeling is reliable on golden cases
- OCR extracts useful terminal and code text

---

## Milestone 3 — Event extraction
### Scope
- change detector
- event builder

### Output
- event timeline

### Done when
- event list is readable and matches human review reasonably

---

## Milestone 4 — Context graph
### Scope
- state memory
- retrieval links
- causal connections

### Output
- context graph
- linked event explanations

### Done when
- RViz/Gazebo segments are connected to earlier code segments correctly

---

## Milestone 5 — Narrative generation
### Scope
- objective narration
- conceptual narration
- beginner rewrite

### Output
- three transcript layers

### Done when
- final transcript reads fluidly and stays grounded in evidence

---

## Milestone 6 — Tested system
### Scope
- automated evaluation
- golden references
- regression suite
- manual QA workflow

### Output
- pass/fail reports
- quality dashboard
- test cases

### Done when
- you can run one command and obtain both transcript outputs and a quality report

---

## 8. Input / output map of the full system

## Main production input
- `video.mp4`

## Main production outputs
- `manifest.json`
- `segments.json`
- `frames/`
- `crops/`
- `ocr_blocks.jsonl`
- `frame_labels.jsonl`
- `changes.jsonl`
- `events.jsonl`
- `context_graph.json`
- `objective_timeline.md`
- `conceptual_timeline.md`
- `final_teaching_transcript.md`
- `quality_report.json`

---

## 9. Example processing flow

```text
video.mp4
  -> ingest
  -> segmentation
  -> adaptive sampling
  -> crop detection
  -> OCR
  -> screen classification
  -> change detection
  -> event builder
  -> context graph
  -> objective narration
  -> conceptual narration
  -> final teaching transcript
  -> evaluation report
```

---

## 10. Recommended first build sequence

Implement in this exact order:

1. `ingest_video.py`
2. `segment_video.py`
3. `sample_frames.py`
4. `detect_regions.py`
5. `run_ocr.py`
6. `classify_frames.py`
7. `detect_changes.py`
8. `build_events.py`
9. `build_context_graph.py`
10. `write_objective_timeline.py`
11. `write_conceptual_timeline.py`
12. `write_final_teaching_transcript.py`
13. `run_evaluation.py`

---

## 11. What to optimize first

Prioritize these quality levers first:

1. OCR quality on editor/terminal
2. good segment boundaries
3. reliable event extraction
4. context linking across code -> RViz -> Gazebo
5. final beginner-friendly rewrite

Do **not** optimize first for:
- full real-time speed
- fancy UI
- perfect clip-based video reasoning

---

## 12. Definition of success

The project is successful when:

- one silent screen recording can be processed fully offline,
- the system outputs a readable, chaptered, beginner-friendly explanation,
- key code and terminal moments are captured,
- RViz and Gazebo outputs are linked to earlier implementation steps,
- the testing system can verify stage outputs and produce pass/fail reports.

---

## 13. Final recommendation

For your hardware and quality goal, the implementation should be:

**screenshot-first, event-driven, memory-backed, multi-pass narration with a dedicated tested system**

That will give better results than relying only on a raw long-video chat model.

