# Local Video Tutorial Understanding Architecture

## Objective
Design a fully local system that turns one long screen recording into:
1. a timestamped **evidence transcript**,
2. a fluent **beginner-friendly teaching transcript**,
3. chapter summaries,
4. searchable event memory,
5. screenshot and clip evidence linked to the explanations.

Target video type:
- coding session,
- algorithm implementation,
- terminal execution,
- RViz visualization,
- Gazebo simulation,
- with or without audio.

---

## Key principle
This system should **not** behave like a single black-box video chatbot.

It should behave like a **multi-layer analyst**:
- one layer sees the screen,
- one layer extracts exact visible evidence,
- one layer tracks what changed over time,
- one layer builds long-range context,
- one layer writes the final explanation.

That is how you get high quality.

---

## High-level architecture

```text
Input video
  -> Ingest layer
  -> Timeline segmentation layer
  -> Adaptive screenshot / clip extraction layer
  -> OCR + region parsing layer
  -> Visual reasoning layer
  -> Event graph + long-memory layer
  -> Multi-pass writing layer
  -> Final output package
```

---

## Input

### Primary input
- one full screen recording

### Optional secondary inputs
- project repository path
- file tree snapshot
- prompt describing topic, e.g. "A* algorithm tutorial"
- expected audience, e.g. "beginner with no robotics background"
- audio track if narration exists

---

## Output

### 1) Evidence transcript
Conservative and grounded.

Example entry:
- `05:12–05:38` editor window shows a function named `heuristic`
- a new score-related calculation appears
- terminal is not active
- confidence: high

### 2) Teaching transcript
Fluid explanation.

Example:
- "In this section, the author appears to define the heuristic function used by A*. This function estimates how far each candidate node is from the goal, which helps the planner prioritize promising paths before testing them in visualization."

### 3) Chapter summary
Example:
- setup
- node structure
- heuristic logic
- queue and expansion
- first run
- RViz validation
- Gazebo validation
- bug fix and rerun

### 4) Searchable memory
Questions supported later:
- where did the open set first appear?
- when did RViz first display a valid path?
- what happened before the first compile error?

---

## Layer-by-layer design

## Layer 1 — Ingest layer
### Responsibilities
- validate input video
- extract metadata
- detect resolution, fps, duration
- extract audio if present
- create working directory for the run

### Input
- raw video file

### Output
- normalized run manifest
- metadata JSON
- audio file if present

### Typical fields
```json
{
  "video_id": "run_001",
  "fps": 30,
  "width": 1920,
  "height": 1080,
  "duration_sec": 1820.4,
  "has_audio": false
}
```

---

## Layer 2 — Timeline segmentation layer
### Goal
Break the long recording into meaningful segments.

### Why this matters
A single 20- or 40-minute recording is too long to understand correctly in one pass. Segment first, reason second.

### Segmentation sources
1. scene/content shifts
2. window/layout changes
3. editor text deltas
4. terminal output bursts
5. RViz/Gazebo motion onset
6. pauses and stable periods

### Output
A list of segments:
```json
{
  "segment_id": "seg_014",
  "t_start": 312.2,
  "t_end": 349.8,
  "type": "code_edit",
  "reason": "editor content changed significantly"
}
```

### Important design note
For screen recordings, scene detection alone is too weak. Add a custom screen-diff segmenter.

---

## Layer 3 — Adaptive screenshot and clip extraction
### Goal
Sample the video intelligently instead of uniformly.

### Strategy
- sparse screenshots during static moments,
- dense screenshots during editing,
- short video clips during motion-heavy RViz/Gazebo moments.

### Why
You care about quality, not cheapest inference.

### Example policy
- stable editor: one frame every 2–5 seconds
- active typing/editing: 2–6 frames per second around changes
- terminal flood: frame on output change
- Gazebo motion: short clip + keyframes
- RViz dynamic update: keyframes + diff frames

### Output
- keyframes
- keyframe groups
- short clips
- crop job list

---

## Layer 4 — Region parsing and OCR
### Goal
Extract exact visible text and screen structure.

### Screen regions to detect
- code editor pane
- terminal pane
- side bar / file tree
- tab bar
- RViz panels
- Gazebo viewport
- browser/docs area

### Why region parsing matters
Full-screen OCR is noisy. Cropped OCR gives much higher quality.

### OCR passes
#### Pass A — broad OCR
Runs on most important frames.

#### Pass B — focused OCR
Runs only on selected regions:
- terminal error block
- function definition area
- editor tabs
- RViz labels

#### Pass C — verifier OCR
Runs on difficult cases only.

### Output example
```json
{
  "frame_id": "f_000234",
  "region": "terminal",
  "text": "ros2 launch planner demo.launch.py",
  "confidence": 0.93
}
```

---

## Layer 5 — Visual reasoning layer
### Goal
Interpret what the screenshots and clips mean.

### Core tasks
- classify screen type,
- explain what changed,
- infer likely user intent,
- connect visible output to prior code changes,
- produce structured event summaries.

### Example structured event
```json
{
  "event_id": "ev_044",
  "segment_id": "seg_014",
  "screen_type": "code_editor",
  "event_type": "algorithm_logic_update",
  "summary": "The author appears to add heuristic scoring used by A* node prioritization.",
  "visible_evidence": [
    "function named heuristic appears",
    "new score calculation lines are visible"
  ],
  "confidence": 0.82
}
```

### Important design rule
The VLM should return **structured JSON first**, not final polished prose.

---

## Layer 6 — Event graph and long-memory layer
### Goal
Preserve continuity across the whole tutorial.

### Why this is essential
Without memory, the explanation becomes fragmented and repetitive.

### Event graph nodes
Examples:
- `open_project_file`
- `define_node_structure`
- `implement_heuristic`
- `initialize_open_set`
- `run_build`
- `observe_compile_error`
- `launch_rviz`
- `path_visible_in_rviz`
- `launch_gazebo`
- `robot_motion_detected`
- `fix_bug`

### Edge types
- temporal order
- dependency
- validation
- correction
- continuation

### Example relations
- `implement_heuristic -> run_build`
- `run_build -> launch_rviz`
- `launch_rviz -> path_visible_in_rviz`
- `path_visible_in_rviz -> launch_gazebo`
- `launch_gazebo -> robot_motion_detected`

### State store
Keep rolling state such as:
- current file
- current function/class
- current algorithm phase
- latest terminal status
- current simulator status
- current explanation target for readers

### Retrieval store
Embed and index:
- OCR summaries
- event summaries
- chapter notes
- screenshots and clips metadata

This allows later reasoning with prior context.

---

## Layer 7 — Multi-pass writing layer
This is where quality is won.

### Pass 1 — literal evidence pass
Write only what is visible.

Example:
- "The editor shows a function called `heuristic` and a cost expression below it."

### Pass 2 — local meaning pass
Explain likely purpose.

Example:
- "This likely introduces the score estimate used to rank candidate nodes in A*."

### Pass 3 — global stitching pass
Connect segments into a fluid narrative.

Example:
- "After defining the heuristic, the tutorial moves into execution, then switches to RViz to visually confirm the planner output before validating motion in Gazebo."

### Pass 4 — pedagogy rewrite pass
Rewrite for a beginner audience.

Rules:
- do not assume robotics knowledge,
- explain RViz and Gazebo briefly when they first appear,
- connect code to visible behavior,
- reduce jargon,
- add why each phase matters.

---

## Layer 8 — Final output packaging
### Files to emit
- `evidence_transcript.jsonl`
- `evidence_transcript.md`
- `teaching_transcript.md`
- `chapter_summary.md`
- `event_graph.json`
- `important_frames/`
- `ocr_blocks.jsonl`
- `run_manifest.json`

### Optional exports
- HTML report
- searchable SQLite bundle
- screenshot PDF handout
- QA-ready retrieval pack

---

## Core data objects

## 1. Frame object
```json
{
  "frame_id": "f_000234",
  "timestamp": 314.82,
  "path": "workspace/frames/f_000234.png",
  "segment_id": "seg_014",
  "screen_type": "code_editor"
}
```

## 2. OCR block
```json
{
  "frame_id": "f_000234",
  "region": "editor",
  "text": "float heuristic(Node a, Node b)",
  "confidence": 0.91
}
```

## 3. Event object
```json
{
  "event_id": "ev_044",
  "t_start": 312.2,
  "t_end": 349.8,
  "event_type": "algorithm_logic_update",
  "summary": "Adds heuristic scoring logic.",
  "linked_prior_events": ["ev_031"],
  "confidence": 0.82
}
```

## 4. Chapter object
```json
{
  "chapter_id": "ch_03",
  "title": "Adding the A* scoring logic",
  "t_start": 312.2,
  "t_end": 421.4,
  "events": ["ev_044", "ev_045", "ev_046"]
}
```

---

## How RViz and Gazebo should be explained
The system should explicitly teach what these tools are.

### When RViz first appears
Explain:
- RViz is a robotics visualization tool,
- it is used here to inspect internal results such as path markers or map-aligned output,
- it helps confirm that the planning result exists before checking full robot motion.

### When Gazebo first appears
Explain:
- Gazebo is a robotics simulator,
- it is used here to test behavior in a simulated world,
- this stage validates whether the code causes the robot to move as expected, not just whether a path was computed.

This is essential for a beginner-friendly transcript.

---

## Silent video vs narrated video

### Silent video
Output is a **visual transcript**:
- no speech-to-text,
- all narration is derived from visual evidence and context.

### Narrated video
Pipeline adds ASR:
- speech transcript,
- alignment between spoken explanation and screen evidence,
- fused transcript combining both.

---

## Quality controls

### 1. Confidence-aware writing
If OCR confidence is low, the final narrative should say:
- "The code appears to..."
- "The visible text suggests..."

### 2. Cross-checking
When OCR and VLM disagree:
- mark segment for re-check,
- run verifier OCR,
- optionally rerun with another crop.

### 3. Evidence-first generation
Never write final tutorial prose directly from raw video.
Always write from:
- extracted evidence,
- event graph,
- retrieved context.

### 4. Beginner-first style rules
- define technical tools on first mention,
- explain why each step matters,
- avoid assuming ROS knowledge,
- connect code to outcome.

---

## End-to-end flow example

```text
Input video
  -> metadata extracted
  -> segments created
  -> keyframes and clips extracted
  -> OCR runs on cropped regions
  -> VLM explains important moments
  -> event graph updated
  -> retrieval pulls relevant earlier context
  -> chapter summaries generated
  -> final teaching transcript written
  -> output package saved
```

---

## Recommended default operating mode
For your use case, the best default is:

### Hybrid screenshot-first mode
- screenshots for code/terminal precision,
- short clips for RViz/Gazebo motion,
- event graph for consistency,
- final pedagogy rewrite for readability.

This is the best architecture for high-quality local tutorial understanding.

---

## Final system promise
If implemented correctly, this architecture produces a transcript that is:
- grounded in visible evidence,
- consistent across the whole recording,
- able to connect code to RViz/Gazebo output,
- readable by someone without robotics background,
- suitable for study material, indexing, and later tutorial repurposing.
