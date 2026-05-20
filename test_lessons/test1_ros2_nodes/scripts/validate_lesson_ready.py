#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT / "reports"


def read_history() -> list[dict[str, Any]]:
    path = ROOT / "execution" / "history.jsonl"
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def file_has(path: Path, needle: str) -> bool:
    return path.exists() and needle in path.read_text(encoding="utf-8", errors="replace")


def check_file(path: Path) -> dict[str, Any]:
    return {
        "path": str(path.relative_to(ROOT)),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
    }


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    expected_files = [
        ROOT / "curriculum" / "learning_outcomes.json",
        ROOT / "curriculum" / "diagram_plan.json",
        ROOT / "execution" / "execution_plan.json",
        ROOT / "execution" / "history.jsonl",
        ROOT / "visuals" / "workspace_package_layout.svg",
        ROOT / "visuals" / "workspace_package_layout.png",
        ROOT / "visuals" / "node_topic_message_flow.svg",
        ROOT / "visuals" / "node_topic_message_flow.png",
        ROOT / "visuals" / "topic_change_same_nodes.svg",
        ROOT / "visuals" / "topic_change_same_nodes.png",
        ROOT / "visuals" / "visual_manifest.json",
        ROOT / "recording" / "storyboard.json",
        ROOT / "recording" / "storyboard.md",
        ROOT / "recording" / "recording_script.md",
    ]

    history = read_history()
    passed_steps = {record.get("step") for record in history if record.get("status") == "passed"}
    required_steps = {"build_workspace", "run_smoke_test", "run_topic_change_demo"}

    checks = {
        "required_files": [check_file(path) for path in expected_files],
        "history_steps": {
            "required": sorted(required_steps),
            "passed": sorted(passed_steps),
            "ok": required_steps.issubset(passed_steps),
        },
        "log_evidence": {
            "default_count_reached_20": file_has(ROOT / "execution" / "logs" / "default_counter_publisher.log", "published count=20 topic=/lesson/count"),
            "default_transform_reached_40": file_has(ROOT / "execution" / "logs" / "default_number_transformer.log", "published transformed=40 on /lesson/doubled"),
            "default_listener_received_status": file_has(ROOT / "execution" / "logs" / "default_status_listener.log", "heard status"),
            "changed_topic_count_reached_20": file_has(ROOT / "execution" / "logs" / "topic_change_counter_publisher.log", "published count=20 topic=/lesson/raw_temperature"),
            "changed_topic_transform_reached_200": file_has(ROOT / "execution" / "logs" / "topic_change_number_transformer.log", "published transformed=200 on /lesson/temperature_scaled"),
            "changed_topic_listener_received_status": file_has(ROOT / "execution" / "logs" / "topic_change_status_listener.log", "heard status"),
        },
    }

    files_ok = all(item["exists"] and item["size_bytes"] > 0 for item in checks["required_files"])
    logs_ok = all(checks["log_evidence"].values())
    ready = files_ok and checks["history_steps"]["ok"] and logs_ok

    report = {
        "lesson_id": "test1_ros2_nodes",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ready_for_recording": ready,
        "checks": checks,
    }
    report_path = REPORTS_DIR / "pre_recording_qa.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if ready:
        print(f"Lesson is ready for recording. QA: {report_path.relative_to(ROOT)}")
        return 0

    print(f"Lesson is not ready for recording. QA: {report_path.relative_to(ROOT)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
