from __future__ import annotations

from collections import defaultdict
from html import escape
from os.path import relpath

from screen_instructor.artifacts import load_events, load_frames, load_manifest, load_ocr_blocks
from screen_instructor.jsonio import read_json

from .common import StageContext


def _safe_read_json(path):
    if not path.exists():
        return {}
    try:
        payload = read_json(path)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _summary_rows(items: list[tuple[str, object]]) -> str:
    return "".join(
        f"<tr><th>{escape(label)}</th><td>{escape(str(value))}</td></tr>"
        for label, value in items
    )


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    frames = load_frames(context.run_paths.frame_manifest_path)
    events = load_events(context.run_paths.events_path)
    ocr_blocks = load_ocr_blocks(context.run_paths.ocr_path)
    stage_summary = _safe_read_json(context.run_paths.stage_summary_path)
    component_summary = _safe_read_json(context.run_paths.component_summary_path)
    render_manifest = _safe_read_json(context.run_paths.render_manifest_path)
    narration_manifest = _safe_read_json(context.run_paths.narration_manifest_path)
    ocr_quality = _safe_read_json(context.run_paths.ocr_quality_report_path)
    script_quality = _safe_read_json(context.run_paths.reports_dir / "script_quality.json")

    ocr_by_frame: dict[str, list[str]] = defaultdict(list)
    for block in ocr_blocks:
        if block.text:
            ocr_by_frame[block.frame_id].append(f"{block.region_type}: {block.text}")

    rows: list[str] = []
    for frame in frames[:20]:
        image_path = relpath(frame.path, start=context.run_paths.reports_dir)
        ocr_text = "<br>".join(escape(item) for item in ocr_by_frame.get(frame.frame_id, ["no OCR"]))
        rows.append(
            "<tr>"
            f"<td>{escape(frame.frame_id)}</td>"
            f"<td>{frame.timestamp:.2f}</td>"
            f"<td><img src='{escape(str(image_path))}' width='320'></td>"
            f"<td>{ocr_text}</td>"
            "</tr>"
        )

    event_items = "".join(
        f"<li><strong>{escape(event.title)}</strong>: {escape(event.summary)}</li>"
        for event in events[:30]
    )
    stages_payload = stage_summary.get("stages", {}) if isinstance(stage_summary.get("stages", {}), dict) else {}
    stage_rows = "".join(
        "<tr>"
        f"<td>{escape(stage)}</td>"
        f"<td>{escape(str(entry.get('status', 'unknown')))}</td>"
        f"<td>{escape(str(entry.get('duration_sec', '')))}</td>"
        f"<td>{escape(str(entry.get('log_path', '')))}</td>"
        "</tr>"
        for stage, entry in stages_payload.items()
        if isinstance(entry, dict)
    )
    components_payload = component_summary.get("components", {}) if isinstance(component_summary.get("components", {}), dict) else {}
    component_rows = "".join(
        "<tr>"
        f"<td>{escape(str(record.get('order', '')))}</td>"
        f"<td>{escape(component_id)}</td>"
        f"<td>{escape(str(record.get('status', 'unknown')))}</td>"
        f"<td>{escape(str(record.get('output_path', '')))}</td>"
        "</tr>"
        for component_id, record in sorted(components_payload.items())
        if isinstance(record, dict)
    )
    run_rows = _summary_rows(
        [
            ("Final video", render_manifest.get("final_lecture_path", "missing")),
            ("Audio strategy", render_manifest.get("audio_strategy", "unknown")),
            ("Alignment", render_manifest.get("alignment", {})),
            ("Generated narration", narration_manifest.get("status", "missing")),
            ("Voice chunks", narration_manifest.get("quality_checks", {}).get("chunk_count", "unknown") if isinstance(narration_manifest.get("quality_checks"), dict) else "unknown"),
            ("OCR quality", ocr_quality.get("quality_gate_status", "missing")),
            ("Script quality", script_quality.get("status", "missing")),
        ]
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Review {escape(manifest.run_id)}</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem; }}
    table {{ border-collapse: collapse; width: 100%; margin-bottom: 1.5rem; }}
    td, th {{ border: 1px solid #ccc; padding: 0.5rem; vertical-align: top; }}
    th {{ text-align: left; background: #f5f5f5; }}
    img {{ border: 1px solid #ddd; }}
  </style>
</head>
<body>
  <h1>Run Review: {escape(manifest.run_id)}</h1>
  <p>Source video: {escape(manifest.source_video_path)}</p>
  <h2>Run Summary</h2>
  <table><tbody>{run_rows}</tbody></table>
  <h2>Component Status</h2>
  <table>
    <thead><tr><th>Order</th><th>Component</th><th>Status</th><th>Output</th></tr></thead>
    <tbody>{component_rows}</tbody>
  </table>
  <h2>Stage Logs</h2>
  <table>
    <thead><tr><th>Stage</th><th>Status</th><th>Duration</th><th>Log</th></tr></thead>
    <tbody>{stage_rows}</tbody>
  </table>
  <h2>Events</h2>
  <ul>{event_items}</ul>
  <h2>Sampled Frames</h2>
  <table>
    <thead><tr><th>Frame</th><th>Timestamp</th><th>Image</th><th>OCR</th></tr></thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
</body>
</html>
"""
    output_path = context.run_paths.reports_dir / "review.html"
    output_path.write_text(html, encoding="utf-8")
    return {"review_path": str(output_path)}
