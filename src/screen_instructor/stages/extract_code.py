from __future__ import annotations

import subprocess
from pathlib import Path

from screen_instructor.artifacts import load_manifest, load_source_bundle
from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.schemas import CodeSnapshot
from screen_instructor.storage import record_artifact

from .common import StageContext, sha256_file


def _is_excluded(path: Path, workspace: Path, excluded_dirs: set[str]) -> bool:
    relative_parts = path.relative_to(workspace).parts
    return any(part in excluded_dirs for part in relative_parts)


def _role(path: Path) -> str:
    name = path.name.lower()
    suffix = path.suffix.lower()
    if name == "package.xml":
        return "ros_package_manifest"
    if name == "cmakelists.txt":
        return "cmake_build_file"
    if name in {"setup.py", "setup.cfg", "pyproject.toml"}:
        return "python_package_config"
    if name.endswith(".launch.py"):
        return "ros_launch_file"
    if suffix in {".urdf", ".xacro", ".sdf", ".world"}:
        return "robot_simulation_description"
    if suffix in {".yaml", ".yml"}:
        return "configuration"
    if suffix in {".cpp", ".hpp", ".cc", ".c", ".h", ".py"}:
        return "source_code"
    return "project_file"


def _excerpt(path: Path, max_chars: int = 2000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except OSError:
        return ""


def _git_summary(workspace: Path) -> dict[str, object]:
    if not (workspace / ".git").exists():
        return {"is_git_repo": False}

    def run_git(args: list[str]) -> str:
        completed = subprocess.run(
            ["git", "-C", str(workspace), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return completed.stdout.strip() if completed.returncode == 0 else ""

    return {
        "is_git_repo": True,
        "branch": run_git(["branch", "--show-current"]),
        "head": run_git(["rev-parse", "--short", "HEAD"]),
        "status_short": run_git(["status", "--short"]).splitlines(),
        "diff_stat": run_git(["diff", "--stat"]),
    }


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    bundle = load_source_bundle(context.run_paths.source_bundle_path)
    workspace = Path(bundle.workspace_folder) if bundle.workspace_folder else None
    sources_config = context.config["sources"]
    excluded_dirs = set(sources_config["exclude_dirs"])
    extensions = set(sources_config["code_extensions"])
    max_file_bytes = int(sources_config["max_file_bytes"])

    snapshots: list[CodeSnapshot] = []
    notes: list[str] = []
    git_summary: dict[str, object] = {"is_git_repo": False}

    if workspace and workspace.exists() and workspace.is_dir():
        git_summary = _git_summary(workspace)
        for path in sorted(workspace.rglob("*")):
            if not path.is_file() or _is_excluded(path, workspace, excluded_dirs):
                continue
            relative = path.relative_to(workspace)
            if path.name not in {"package.xml", "CMakeLists.txt", "setup.py", "setup.cfg", "pyproject.toml"} and path.suffix not in extensions and not path.name.endswith(".launch.py"):
                continue
            size = path.stat().st_size
            if size > max_file_bytes:
                notes.append(f"skipped large file: {relative}")
                continue
            snapshots.append(
                CodeSnapshot(
                    file_id=f"code_{len(snapshots) + 1:05d}",
                    path=str(path),
                    relative_path=str(relative),
                    role=_role(path),
                    size_bytes=size,
                    sha256=sha256_file(path),
                    excerpt=_excerpt(path),
                )
            )
    elif workspace:
        notes.append(f"workspace folder not found: {workspace}")
    else:
        notes.append("no workspace folder provided")

    write_jsonl(context.run_paths.code_snapshot_path, [snapshot.to_dict() for snapshot in snapshots])
    write_json(context.run_paths.git_diff_summary_path, git_summary)
    record_artifact(context.database_path, manifest.run_id, "code_snapshot", context.run_paths.code_snapshot_path)
    record_artifact(context.database_path, manifest.run_id, "git_diff_summary", context.run_paths.git_diff_summary_path)
    return {
        "file_count": len(snapshots),
        "is_git_repo": bool(git_summary.get("is_git_repo")),
        "notes": notes,
    }
