from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class CommandError(RuntimeError):
    """Raised when a subprocess fails."""


@dataclass(slots=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


def command_exists(name: str) -> bool:
    return shutil.which(name) is not None


def run_command(command: list[str], cwd: Path | None = None) -> CommandResult:
    completed = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise CommandError(
            f"Command failed ({completed.returncode}): {' '.join(command)}\n{completed.stderr.strip()}"
        )
    return CommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def probe_json(command: list[str], cwd: Path | None = None) -> dict[str, Any]:
    result = run_command(command, cwd=cwd)
    payload = json.loads(result.stdout or "{}")
    if not isinstance(payload, dict):
        raise ValueError("Expected JSON object payload from subprocess.")
    return payload
