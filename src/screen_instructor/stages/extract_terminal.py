from __future__ import annotations

import re
from pathlib import Path

from screen_instructor.artifacts import load_manifest, load_source_bundle
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import TerminalChunk, TerminalCommand
from screen_instructor.storage import record_artifact

from .common import StageContext


PROMPT_PATTERN = re.compile(r"^(?:\[[^\]]+\]\s*)?(?:[\w.-]+@[\w.-]+:[^#$\n]*|[^#$\n]{0,80})?([$#])\s+(?P<command>.+)$")
ROS_COMMAND_PATTERN = re.compile(r"\b(?:ros2|colcon|rviz2|gazebo|gz)\b.+")
ERROR_PATTERN = re.compile(r"\b(error|failed|exception|traceback|not found|missing|undefined|cmake error)\b", re.IGNORECASE)


def _category(command: str, output: str) -> str:
    lowered = f"{command}\n{output}".lower()
    if "colcon build" in lowered or "cmake" in lowered:
        return "build"
    if "source " in lowered and "setup" in lowered:
        return "source_workspace"
    if "ros2 launch" in lowered:
        return "launch"
    if "ros2 run" in lowered:
        return "run_node"
    if "ros2 topic" in lowered:
        return "topic"
    if "ros2 service" in lowered:
        return "service"
    if "ros2 action" in lowered:
        return "action"
    if "ros2 bag" in lowered:
        return "bag"
    if "rviz2" in lowered or "rviz" in lowered:
        return "rviz"
    if "gazebo" in lowered or re.search(r"\bgz\b", lowered):
        return "gazebo"
    if ERROR_PATTERN.search(lowered):
        return "error"
    return "terminal"


def _status(output: str) -> str:
    return "error" if ERROR_PATTERN.search(output) else "observed"


def _parse_prompted_commands(text: str, evidence_path: str) -> list[TerminalCommand]:
    commands: list[tuple[str, list[str]]] = []
    current_command: str | None = None
    current_output: list[str] = []
    for line in text.splitlines():
        match = PROMPT_PATTERN.match(line.strip())
        if match:
            if current_command is not None:
                commands.append((current_command, current_output))
            current_command = match.group("command").strip()
            current_output = []
        elif current_command is not None:
            current_output.append(line)
    if current_command is not None:
        commands.append((current_command, current_output))

    return [
        TerminalCommand(
            command_id=f"term_cmd_{index:05d}",
            command=command,
            output_excerpt="\n".join(output).strip()[:1200],
            category=_category(command, "\n".join(output)),
            status=_status("\n".join(output)),
            evidence_path=evidence_path,
        )
        for index, (command, output) in enumerate(commands, start=1)
    ]


def _parse_unprompted_commands(text: str, evidence_path: str) -> list[TerminalCommand]:
    matches = [match.group(0).strip() for match in ROS_COMMAND_PATTERN.finditer(text)]
    return [
        TerminalCommand(
            command_id=f"term_cmd_{index:05d}",
            command=command,
            output_excerpt="",
            category=_category(command, ""),
            status="observed",
            evidence_path=evidence_path,
        )
        for index, command in enumerate(matches, start=1)
    ]


def _chunks(text: str, evidence_path: str, chunk_size: int = 2200) -> list[TerminalChunk]:
    chunks: list[TerminalChunk] = []
    cursor = 0
    while cursor < len(text):
        chunk_text = text[cursor : cursor + chunk_size].strip()
        if chunk_text:
            chunks.append(
                TerminalChunk(
                    chunk_id=f"term_chunk_{len(chunks) + 1:05d}",
                    text=chunk_text,
                    category=_category("", chunk_text),
                    evidence_path=evidence_path,
                )
            )
        cursor += chunk_size
    return chunks


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    bundle = load_source_bundle(context.run_paths.source_bundle_path)
    terminal_log = Path(bundle.terminal_log) if bundle.terminal_log else None

    commands: list[TerminalCommand] = []
    chunks: list[TerminalChunk] = []
    notes: list[str] = []
    if terminal_log and terminal_log.exists():
        text = terminal_log.read_text(encoding="utf-8", errors="replace")
        evidence_path = str(terminal_log)
        commands = _parse_prompted_commands(text, evidence_path)
        if not commands:
            commands = _parse_unprompted_commands(text, evidence_path)
        chunks = _chunks(text, evidence_path)
    elif terminal_log:
        notes.append(f"terminal log not found: {terminal_log}")
    else:
        notes.append("no terminal log provided")

    write_jsonl(context.run_paths.terminal_commands_path, [command.to_dict() for command in commands])
    write_jsonl(context.run_paths.terminal_chunks_path, [chunk.to_dict() for chunk in chunks])
    record_artifact(context.database_path, manifest.run_id, "terminal_commands", context.run_paths.terminal_commands_path)
    record_artifact(context.database_path, manifest.run_id, "terminal_chunks", context.run_paths.terminal_chunks_path)
    return {
        "command_count": len(commands),
        "chunk_count": len(chunks),
        "notes": notes,
    }
