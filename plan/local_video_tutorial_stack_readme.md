# Local Video Tutorial Understanding Stack

## Goal
Build a **fully local** system that takes a **screen recording** of code writing + RViz/Gazebo visualization and produces:
- a timestamped evidence transcript,
- a fluid tutorial explanation for beginners,
- chapter summaries,
- searchable events and screenshots.

This stack is optimized for:
- **GPU:** RTX 5060 16GB VRAM
- **System RAM:** 16GB
- **OS target:** Ubuntu
- **Priority:** quality first, then speed

---

## Recommended strategy for this hardware
Do **not** try to run one giant end-to-end video model on the whole recording.

Use a **hybrid local stack**:
1. segment video,
2. extract adaptive screenshots and short clips,
3. run OCR on text-heavy regions,
4. run a local VLM on important frames/clips,
5. build a persistent event/context graph,
6. generate final teaching-quality text with a local text model.

This gives much higher quality than a pure video-chat-only approach on 16GB VRAM.

---

## Core local components

### 1) Video decoding and segmentation
#### FFmpeg
**Role**
- inspect input videos,
- extract frames,
- cut clips,
- generate thumbnails,
- downscale or crop for different passes.

**Why it is in the stack**
- stable base tool for all video ingestion work.

**Use for**
- frame extraction,
- short motion clips,
- audio extraction if a future recording has narration.

#### PySceneDetect
**Role**
- find scene/content changes,
- create initial timeline segmentation.

**Why it is in the stack**
- useful first pass for long recordings,
- can be combined with your own screen-change logic.

**Important note**
For coding videos, scene detection alone is not enough. Add custom diff logic for editor/terminal changes.

---

### 2) OCR layer
#### PaddleOCR (primary OCR)
**Role**
- extract text from editor tabs,
- terminal commands,
- compiler errors,
- RViz labels,
- Gazebo visible text.

**Why recommended**
- strong open-source OCR stack,
- good current multilingual support,
- practical for local GPU/CPU workflows.

**Use mode**
- primary OCR for most frames.

#### docTR (secondary verifier)
**Role**
- second OCR opinion on important frames,
- useful when PaddleOCR is uncertain.

**Why recommended**
- strong detection + recognition pipeline,
- good as a cross-check layer.

**Use mode**
- only on selected important frames to save compute.

#### Optional: GOT-OCR 2.0 or Surya
**Role**
- fallback for difficult crops,
- layout-heavy or hard-to-read text zones.

**Recommendation**
- optional, not first install.
- add only if OCR quality on your videos is insufficient.

---

### 3) Multimodal reasoning layer
#### Qwen2.5-VL 7B Instruct (main local VLM)
**Role**
- explain screenshots and short clips,
- identify what changed,
- connect code edits to RViz/Gazebo output,
- generate structured JSON per event,
- answer timeline questions.

**Why this is the main recommendation**
- supports image and video understanding,
- supports long-context use cases,
- realistic to run locally in quantized form on 16GB VRAM,
- much more practical for your PC than 32B/72B variants.

**Recommended runtime**
- Ollama for easiest local serving,
- or Transformers/vLLM only if you want tighter custom control.

**What to avoid on this hardware**
- Qwen2.5-VL 32B / 72B for routine local inference,
- they are not the right default target for 16GB VRAM.

#### Optional small router VLM
Examples:
- Qwen2.5-VL 3B,
- a smaller local image-text model.

**Role**
- cheap first-pass tagging:
  - editor,
  - terminal,
  - RViz,
  - Gazebo,
  - browser,
  - mixed desktop.

**Why useful**
- saves the 7B model for expensive reasoning only.

---

### 4) Text generation / rewrite layer
#### Qwen2.5 7B Instruct or similar 7B text model
**Role**
- rewrite event logs into clear tutorial prose,
- produce beginner-friendly explanation,
- create chapter summaries,
- create glossary and teaching notes.

**Why separate this from the VLM**
- cleaner pipeline,
- cheaper than calling the VLM for every prose rewrite,
- easier to tune writing style.

**Recommended runtime**
- Ollama.

---

### 5) Speech layer (only when videos have audio)
#### faster-whisper
**Role**
- local speech-to-text,
- timestamped transcript from narration audio.

**Why included**
- your current use case may be silent,
- but this is the correct local ASR layer when audio exists.

**For silent videos**
- it is not used.
- your output becomes a visual transcript, not ASR transcription.

---

### 6) Storage and retrieval layer
#### SQLite first, Postgres later
**Role**
- store events,
- OCR blocks,
- screenshots,
- clip paths,
- summaries,
- confidence scores,
- model outputs.

**Recommendation**
- start with SQLite for simplicity,
- move to Postgres if you want concurrent services and larger indexing.

#### Vector index
Options:
- FAISS,
- Chroma,
- pgvector if you later move to Postgres.

**Role**
- retrieve earlier context,
- answer questions like:
  - where was heuristic introduced?
  - when did RViz first show the path?
  - which segment contains the first compile error?

---

## Runtime recommendation

### Best simple runtime stack
- **Ollama** for Qwen2.5-VL and text model serving
- **Python** orchestration pipeline
- **FFmpeg**
- **PySceneDetect**
- **PaddleOCR**
- **docTR**
- **SQLite + FAISS/Chroma**

This is the best balance of local practicality and quality.

### When to avoid heavier runtimes
Avoid starting with a complex multi-service GPU stack unless you already need:
- distributed inference,
- multi-user serving,
- custom batching infrastructure.

With your PC, quality will come more from the pipeline design than from infrastructure complexity.

---

## Exact recommended local model set

### Install first
1. **Qwen2.5-VL 7B**
   - main multimodal reasoning model
2. **Qwen2.5 7B**
   - final tutorial writing and rewriting
3. **PaddleOCR**
   - main OCR
4. **docTR**
   - OCR verifier for important frames
5. **faster-whisper**
   - only for future narrated videos

### Optional second wave
6. **Qwen2.5-VL 3B**
   - cheap classifier/router
7. **Surya or GOT-OCR 2.0**
   - difficult OCR fallback

### Do not prioritize first on this PC
- giant 32B/72B multimodal models for routine use
- research-only long-video repos as your main production engine
- end-to-end video-only inference without OCR

---

## Service split

### Service A — ingest
- validates input video
- extracts metadata
- creates frame/clip jobs

### Service B — segmentation
- scene detection
- screen-diff segmentation
- event candidate generation

### Service C — OCR
- crops regions
- runs PaddleOCR
- runs docTR on selected frames
- stores text blocks

### Service D — multimodal analysis
- sends screenshots/clips + context to Qwen2.5-VL
- returns structured event summaries

### Service E — memory and retrieval
- stores event graph
- retrieves prior events for context stitching

### Service F — narrative writer
- uses text model to generate:
  - beginner explanation,
  - chapter summaries,
  - final transcript

---

## Recommended processing modes

### Mode 1 — Evidence mode
Output is conservative:
- what was visible,
- what changed,
- extracted text,
- confidence.

### Mode 2 — Interpretation mode
Output adds meaning:
- likely purpose of code edit,
- likely cause of error,
- relation to RViz/Gazebo output.

### Mode 3 — Teaching mode
Output becomes polished:
- explains for a beginner,
- avoids robotics assumptions,
- connects code to simulation clearly.

---

## What to run on GPU vs CPU

### GPU
- Qwen2.5-VL
- text model
- OCR if GPU-enabled
- faster-whisper when used

### CPU
- FFmpeg orchestration
- timeline bookkeeping
- database writes
- metadata and file movement
- some frame diff logic

---

## Practical quality settings

### For code-heavy sections
- crop editor area separately
- crop terminal separately
- store diff between nearby frames
- send both previous and current frame to the VLM when a change is detected

### For RViz/Gazebo sections
- sample short clips around motion changes
- also extract keyframes
- ask the VLM to compare visual output with preceding code event summaries

### For final transcript quality
- do not generate the final prose from raw frames directly
- always generate from the event graph after the full video has been analyzed

---

## Folder layout recommendation
```text
project/
  input/
    videos/
  workspace/
    frames/
    clips/
    crops/
    ocr/
    events/
    summaries/
  models/
  db/
  prompts/
  src/
    ingest/
    segment/
    ocr/
    vision/
    memory/
    writer/
  output/
    evidence_transcript/
    teaching_transcript/
    chapters/
    screenshots/
```

---

## Suggested output artifacts per video
- `evidence_timeline.jsonl`
- `event_graph.json`
- `chapter_summary.md`
- `teaching_transcript.md`
- `important_frames/`
- `ocr_blocks.jsonl`
- `retrieval_index/`

---

## Final recommendation for your PC
If you want the strongest starting stack for **RTX 5060 16GB + 16GB RAM**, use:

- FFmpeg
- PySceneDetect
- PaddleOCR
- docTR
- Qwen2.5-VL 7B
- Qwen2.5 7B
- SQLite
- FAISS or Chroma
- faster-whisper only when audio exists

This is the cleanest high-quality local stack for your tutorial-analysis system.
