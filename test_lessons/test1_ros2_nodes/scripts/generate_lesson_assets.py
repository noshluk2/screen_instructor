#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import textwrap
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
CURRICULUM_DIR = ROOT / "curriculum"
EXECUTION_DIR = ROOT / "execution"
VISUALS_DIR = ROOT / "visuals"
RECORDING_DIR = ROOT / "recording"
REPORTS_DIR = ROOT / "reports"

WIDTH = 1600
HEIGHT = 900

COLORS = {
    "paper": "#f8fafc",
    "ink": "#172033",
    "muted": "#536177",
    "line": "#b8c2d6",
    "workspace": "#dff3f0",
    "package": "#e9e2ff",
    "node": "#fff0c2",
    "topic": "#d7ebff",
    "message": "#e2f8df",
    "accent": "#db5461",
    "dark": "#243447",
    "white": "#ffffff",
}


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int
    title: str
    subtitle: str = ""
    fill: str = COLORS["white"]
    stroke: str = COLORS["line"]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_history() -> list[dict[str, Any]]:
    path = EXECUTION_DIR / "history.jsonl"
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def find_log_line(log_name: str, needle: str) -> str:
    path = EXECUTION_DIR / "logs" / log_name
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if needle in line:
            return line.strip()
    return ""


def ensure_dirs() -> None:
    for path in (VISUALS_DIR, RECORDING_DIR, REPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def svg_text(x: int, y: int, text: str, size: int = 32, weight: int = 500, color: str = COLORS["ink"]) -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="Inter, DejaVu Sans, Arial, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" fill="{color}">{html.escape(text)}</text>'
    )


def svg_wrapped_text(x: int, y: int, text: str, width_chars: int, size: int = 26, color: str = COLORS["muted"]) -> str:
    lines = textwrap.wrap(text, width_chars)
    rendered = []
    for index, line in enumerate(lines):
        rendered.append(svg_text(x, y + index * int(size * 1.35), line, size=size, color=color))
    return "\n".join(rendered)


def svg_box(box: Box, radius: int = 18) -> str:
    subtitle = ""
    if box.subtitle:
        subtitle = svg_wrapped_text(box.x + 28, box.y + 98, box.subtitle, max(16, box.w // 18), 24, COLORS["muted"])
    return f"""
<rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" rx="{radius}" fill="{box.fill}" stroke="{box.stroke}" stroke-width="3"/>
{svg_text(box.x + 28, box.y + 58, box.title, 30, 700)}
{subtitle}
"""


def svg_arrow(x1: int, y1: int, x2: int, y2: int, label: str = "", color: str = COLORS["dark"]) -> str:
    mid_x = (x1 + x2) // 2
    mid_y = (y1 + y2) // 2
    label_svg = ""
    if label:
        label_svg = f"""
<rect x="{mid_x - 128}" y="{mid_y - 38}" width="256" height="48" rx="24" fill="{COLORS['white']}" stroke="{COLORS['line']}" stroke-width="2"/>
{svg_text(mid_x - 102, mid_y - 6, label, 22, 700, color)}
"""
    return f"""
<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="4" marker-end="url(#arrow)"/>
{label_svg}
"""


def svg_canvas(title: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">
<defs>
  <marker id="arrow" markerWidth="16" markerHeight="16" refX="12" refY="8" orient="auto">
    <path d="M2,2 L14,8 L2,14 Z" fill="{COLORS['dark']}"/>
  </marker>
</defs>
<rect width="{WIDTH}" height="{HEIGHT}" fill="{COLORS['paper']}"/>
{svg_text(72, 88, title, 46, 800)}
{body}
</svg>
"""


def save_svg(name: str, title: str, body: str) -> Path:
    path = VISUALS_DIR / f"{name}.svg"
    path.write_text(svg_canvas(title, body), encoding="utf-8")
    return path


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def hex_color(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def draw_wrapped(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font: ImageFont.ImageFont, fill: str, width: int, line_height: int) -> None:
    x, y = xy
    approx_chars = max(10, width // 14)
    for line in textwrap.wrap(text, approx_chars):
        draw.text((x, y), line, font=font, fill=hex_color(fill))
        y += line_height


def draw_box(draw: ImageDraw.ImageDraw, box: Box) -> None:
    draw.rounded_rectangle(
        (box.x, box.y, box.x + box.w, box.y + box.h),
        radius=18,
        fill=hex_color(box.fill),
        outline=hex_color(box.stroke),
        width=3,
    )
    draw.text((box.x + 28, box.y + 26), box.title, font=load_font(30, bold=True), fill=hex_color(COLORS["ink"]))
    if box.subtitle:
        draw_wrapped(draw, (box.x + 28, box.y + 76), box.subtitle, load_font(23), COLORS["muted"], box.w - 56, 34)


def draw_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], label: str = "") -> None:
    draw.line((*start, *end), fill=hex_color(COLORS["dark"]), width=5)
    x1, y1 = start
    x2, y2 = end
    if x2 >= x1:
        points = [(x2, y2), (x2 - 18, y2 - 10), (x2 - 18, y2 + 10)]
    else:
        points = [(x2, y2), (x2 + 18, y2 - 10), (x2 + 18, y2 + 10)]
    draw.polygon(points, fill=hex_color(COLORS["dark"]))
    if label:
        mid_x = (x1 + x2) // 2
        mid_y = (y1 + y2) // 2
        draw.rounded_rectangle((mid_x - 130, mid_y - 36, mid_x + 130, mid_y + 16), radius=22, fill=hex_color(COLORS["white"]), outline=hex_color(COLORS["line"]), width=2)
        draw.text((mid_x - 104, mid_y - 24), label, font=load_font(21, bold=True), fill=hex_color(COLORS["dark"]))


def save_png(name: str, title: str, boxes: list[Box], arrows: list[tuple[tuple[int, int], tuple[int, int], str]], notes: list[tuple[int, int, str]] | None = None) -> Path:
    image = Image.new("RGB", (WIDTH, HEIGHT), hex_color(COLORS["paper"]))
    draw = ImageDraw.Draw(image)
    draw.text((72, 42), title, font=load_font(46, bold=True), fill=hex_color(COLORS["ink"]))
    for box in boxes:
        draw_box(draw, box)
    for start, end, label in arrows:
        draw_arrow(draw, start, end, label)
    for x, y, text in notes or []:
        draw_wrapped(draw, (x, y), text, load_font(25), COLORS["muted"], 560, 36)
    path = VISUALS_DIR / f"{name}.png"
    image.save(path)
    return path


def generate_workspace_layout() -> dict[str, str]:
    name = "workspace_package_layout"
    boxes = [
        Box(120, 170, 1360, 560, "ros2_ws", "The workspace groups source packages and generated build outputs.", COLORS["workspace"]),
        Box(210, 285, 460, 300, "src/", "Source packages live here before colcon builds them.", COLORS["white"]),
        Box(760, 285, 560, 300, "lesson_nodes_py", "A Python ROS2 package with metadata, entry points, and node code.", COLORS["package"]),
        Box(210, 655, 300, 110, "build/", "Temporary build files", COLORS["white"]),
        Box(560, 655, 300, 110, "install/", "Runnable setup files", COLORS["white"]),
        Box(910, 655, 300, 110, "log/", "Build logs", COLORS["white"]),
    ]
    arrows = [((670, 435), (760, 435), "package")]
    body = "\n".join(svg_box(box) for box in boxes) + svg_arrow(670, 435, 760, 435, "package")
    save_svg(name, "ROS2 Workspace And Package", body)
    save_png(name, "ROS2 Workspace And Package", boxes, arrows)
    return {"diagram_id": name, "svg": f"visuals/{name}.svg", "png": f"visuals/{name}.png"}


def generate_node_flow() -> dict[str, str]:
    name = "node_topic_message_flow"
    boxes = [
        Box(70, 270, 270, 170, "counter_publisher", "Publishes increasing Int32 values.", COLORS["node"]),
        Box(410, 270, 250, 170, "/lesson/count", "Topic carrying std_msgs/msg/Int32.", COLORS["topic"]),
        Box(730, 270, 270, 170, "number_transformer", "Subscribes, doubles, and republishes.", COLORS["node"]),
        Box(1070, 270, 250, 170, "/lesson/doubled", "Topic carrying transformed Int32.", COLORS["topic"]),
        Box(230, 610, 300, 170, "status_announcer", "Converts numbers into String status text.", COLORS["node"]),
        Box(610, 610, 250, 170, "/lesson/status", "Topic carrying std_msgs/msg/String.", COLORS["topic"]),
        Box(940, 610, 270, 170, "status_listener", "Receives and logs String messages.", COLORS["node"]),
    ]
    arrows = [
        ((340, 355), (410, 355), "Int32"),
        ((660, 355), (730, 355), "Int32"),
        ((1000, 355), (1070, 355), "Int32"),
        ((1195, 440), (380, 610), "Int32"),
        ((530, 695), (610, 695), "String"),
        ((860, 695), (940, 695), "String"),
    ]
    body = "\n".join(svg_box(box) for box in boxes)
    body += "\n" + "\n".join(svg_arrow(*start, *end, label) for start, end, label in arrows)
    body += "\n" + svg_wrapped_text(72, 145, "Nodes do not call each other directly. They agree on topic names and message types.", 80, 28, COLORS["muted"])
    save_svg(name, "Nodes Communicating Over Topics", body)
    save_png(name, "Nodes Communicating Over Topics", boxes, arrows, [(72, 138, "Nodes do not call each other directly. They agree on topic names and message types.")])
    return {"diagram_id": name, "svg": f"visuals/{name}.svg", "png": f"visuals/{name}.png"}


def generate_topic_change() -> dict[str, str]:
    name = "topic_change_same_nodes"
    boxes = [
        Box(100, 210, 610, 210, "Default topic set", "/lesson/count -> /lesson/doubled -> /lesson/status", COLORS["topic"]),
        Box(890, 210, 610, 210, "Temperature topic set", "/lesson/raw_temperature -> /lesson/temperature_scaled -> /lesson/temperature_status", COLORS["message"]),
        Box(160, 560, 300, 150, "same executables", "counter, transformer, announcer, listener", COLORS["package"]),
        Box(650, 560, 300, 150, "changed parameters", "input_topic, output_topic, label, multiplier", COLORS["node"]),
        Box(1140, 560, 300, 150, "same contracts", "Int32 between numeric nodes, String for status", COLORS["package"]),
    ]
    arrows = [
        ((710, 315), (890, 315), "rename"),
        ((460, 635), (650, 635), "configure"),
        ((950, 635), (1140, 635), "preserve types"),
    ]
    body = "\n".join(svg_box(box) for box in boxes)
    body += "\n" + "\n".join(svg_arrow(*start, *end, label) for start, end, label in arrows)
    body += "\n" + svg_wrapped_text(72, 135, "Changing topic names changes the communication address. The node code stays reusable because topics are parameters.", 88, 28, COLORS["muted"])
    save_svg(name, "Changing Topics Without Changing Node Code", body)
    save_png(name, "Changing Topics Without Changing Node Code", boxes, arrows, [(72, 128, "Changing topic names changes the communication address. The node code stays reusable because topics are parameters.")])
    return {"diagram_id": name, "svg": f"visuals/{name}.svg", "png": f"visuals/{name}.png"}


def generate_visuals() -> list[dict[str, str]]:
    return [
        generate_workspace_layout(),
        generate_node_flow(),
        generate_topic_change(),
    ]


def build_storyboard(learning: dict[str, Any], history: list[dict[str, Any]], visuals: list[dict[str, str]]) -> list[dict[str, Any]]:
    visual_by_id = {item["diagram_id"]: item for item in visuals}
    build_line = find_log_line("build.log", "Summary:")
    default_line = find_log_line("default_status_listener.log", "heard status")
    topic_line = find_log_line("topic_change_status_listener.log", "heard status")
    return [
        {
            "scene_id": "scene_001_intro",
            "title": "What we are building",
            "visual": visual_by_id["workspace_package_layout"]["png"],
            "screen_action": "Show the lesson folder, curriculum file, and workspace layout diagram.",
            "narration_goal": "State the five learning outcomes: workspace, package, nodes, topics, and messages.",
            "evidence": [learning["primary_goal"]],
        },
        {
            "scene_id": "scene_002_workspace_package",
            "title": "Workspace and package structure",
            "visual": visual_by_id["workspace_package_layout"]["png"],
            "screen_action": "Open ros2_ws/src/lesson_nodes_py, package.xml, and setup.py.",
            "narration_goal": "Explain that the workspace contains packages, and the package exposes Python node executables.",
            "evidence": ["ros2_ws/src", "package.xml", "setup.py"],
        },
        {
            "scene_id": "scene_003_build",
            "title": "Build with colcon",
            "visual": visual_by_id["workspace_package_layout"]["png"],
            "screen_action": "Run ./scripts/build_workspace.sh or show the saved build.log.",
            "narration_goal": "Connect colcon build to build/install/log outputs and the install setup file.",
            "evidence": [build_line or "build_workspace passed"],
        },
        {
            "scene_id": "scene_004_node_flow",
            "title": "Nodes, topics, and message types",
            "visual": visual_by_id["node_topic_message_flow"]["png"],
            "screen_action": "Show the four node files and the node-topic-message flow diagram.",
            "narration_goal": "Explain that nodes communicate through topic names and typed messages, not direct function calls.",
            "evidence": ["/lesson/count", "/lesson/doubled", "/lesson/status", "std_msgs/msg/Int32", "std_msgs/msg/String"],
        },
        {
            "scene_id": "scene_005_run_default",
            "title": "Run the default topic pipeline",
            "visual": visual_by_id["node_topic_message_flow"]["png"],
            "screen_action": "Run ./scripts/run_smoke_test.sh, then open the default logs.",
            "narration_goal": "Show count values being published, transformed, converted to status text, and received.",
            "evidence": [default_line or "run_smoke_test passed"],
        },
        {
            "scene_id": "scene_006_change_topics",
            "title": "Change topics without changing code",
            "visual": visual_by_id["topic_change_same_nodes"]["png"],
            "screen_action": "Run ./scripts/run_topic_change_demo.sh and compare the changed topic names.",
            "narration_goal": "Explain that the same executables work because topic names are runtime parameters.",
            "evidence": [topic_line or "run_topic_change_demo passed"],
        },
        {
            "scene_id": "scene_007_wrap",
            "title": "Lesson recap",
            "visual": visual_by_id["topic_change_same_nodes"]["png"],
            "screen_action": "Show execution/history.jsonl and summarize the successful checks.",
            "narration_goal": "Reinforce the five learning outcomes and mention that the fixture is ready for recording.",
            "evidence": [record.get("step", "") + ":" + record.get("status", "") for record in history],
        },
    ]


def write_storyboard(storyboard: list[dict[str, Any]]) -> None:
    (RECORDING_DIR / "storyboard.json").write_text(json.dumps(storyboard, indent=2), encoding="utf-8")
    lines = ["# Recording Storyboard", ""]
    for scene in storyboard:
        lines.extend(
            [
                f"## {scene['scene_id']}: {scene['title']}",
                "",
                f"- Visual: `{scene['visual']}`",
                f"- Screen action: {scene['screen_action']}",
                f"- Narration goal: {scene['narration_goal']}",
                "- Evidence:",
            ]
        )
        lines.extend(f"  - {item}" for item in scene["evidence"] if item)
        lines.append("")
    (RECORDING_DIR / "storyboard.md").write_text("\n".join(lines), encoding="utf-8")


def write_recording_script(storyboard: list[dict[str, Any]]) -> None:
    script = """# Recording Script: ROS2 Workspaces, Packages, Nodes, Topics, and Messages

## Scene 1: What we are building

Today we are going to build a small ROS2 Python workspace from scratch. By the end, you should be able to point to the workspace, identify the package, run multiple nodes, explain how topics connect those nodes, and recognize the message types moving through the system.

Show `curriculum/learning_outcomes.json`, then show `visuals/workspace_package_layout.png`.

## Scene 2: Workspace and package

This folder is our ROS2 workspace. The important convention is `ros2_ws/src`: source packages live inside `src`, and build outputs are generated later. Inside `src`, we have one package named `lesson_nodes_py`.

Open `package.xml` and `setup.py`. The metadata tells ROS2 what this package is, and the console entry points tell ROS2 which Python functions can be launched as nodes.

## Scene 3: Build the workspace

Run:

```bash
./scripts/build_workspace.sh
```

After the build, point at `build/`, `install/`, and `log/`. The `install/setup.bash` file is what makes the package available to `ros2 run`.

## Scene 4: Nodes, topics, and messages

Show `visuals/node_topic_message_flow.png`.

We have four nodes. `counter_publisher` publishes integer count messages. `number_transformer` subscribes to those integers and publishes transformed integers. `status_announcer` converts the transformed integer into status text. `status_listener` receives that text.

The key idea is that these nodes do not call each other directly. They communicate through topics, and the topic has a message type. Here the numeric topics use `std_msgs/msg/Int32`, and the status topic uses `std_msgs/msg/String`.

## Scene 5: Run the default topic flow

Run:

```bash
./scripts/run_smoke_test.sh
```

Then open the default logs. Show that `/lesson/count` reaches 20, `/lesson/doubled` reaches 40, and `/lesson/status` receives `doubled value: 40`.

## Scene 6: Change topics without changing node code

Show `visuals/topic_change_same_nodes.png`.

Now we run the same executables with different topic parameters:

```bash
./scripts/run_topic_change_demo.sh
```

The topic names change to `/lesson/raw_temperature`, `/lesson/temperature_scaled`, and `/lesson/temperature_status`. Show that the transformed value reaches 200. The node code stays reusable because the topic names are parameters.

## Scene 7: Recap

Show `execution/history.jsonl`.

We built the workspace, ran the default topic pipeline, then ran the same node code with changed topic names. That covers the lesson outcomes: workspace, package, nodes, topics, and messages.
"""
    (RECORDING_DIR / "recording_script.md").write_text(script, encoding="utf-8")


def write_manifest(learning: dict[str, Any], diagram_plan: dict[str, Any], history: list[dict[str, Any]], visuals: list[dict[str, str]]) -> None:
    manifest = {
        "lesson_id": learning["lesson_id"],
        "lesson_title": learning["lesson_title"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_curriculum": "curriculum/learning_outcomes.json",
        "source_diagram_plan": "curriculum/diagram_plan.json",
        "execution_history": "execution/history.jsonl",
        "visuals": visuals,
        "diagram_plan_count": len(diagram_plan.get("diagrams", [])),
        "history_steps": [record.get("step") for record in history],
        "recording_outputs": [
            "recording/storyboard.json",
            "recording/storyboard.md",
            "recording/recording_script.md",
        ],
    }
    (VISUALS_DIR / "visual_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    ensure_dirs()
    learning = read_json(CURRICULUM_DIR / "learning_outcomes.json")
    diagram_plan = read_json(CURRICULUM_DIR / "diagram_plan.json")
    history = read_history()
    visuals = generate_visuals()
    storyboard = build_storyboard(learning, history, visuals)
    write_storyboard(storyboard)
    write_recording_script(storyboard)
    write_manifest(learning, diagram_plan, history, visuals)
    print(f"Generated {len(visuals)} diagrams and recording assets in {ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
