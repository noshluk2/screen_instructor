from __future__ import annotations

import json
from pathlib import Path
from typing import Any


CONFIG_FILENAMES = (
    "app.yaml",
    "sampling.yaml",
    "ocr.yaml",
    "vlm.yaml",
    "voice.yaml",
    "sources.yaml",
    "testing.yaml",
)


def _try_parse_yaml(text: str) -> Any:
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError as exc:  # pragma: no cover - only hit without pyyaml
        raise ValueError("Config is not JSON and PyYAML is not installed.") from exc
    return yaml.safe_load(text)


def load_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = _try_parse_yaml(text)
    if not isinstance(value, dict):
        raise ValueError(f"Expected mapping in config file: {path}")
    return value


def load_all_configs(repo_root: Path) -> dict[str, Any]:
    config_dir = repo_root / "configs"
    merged: dict[str, Any] = {}
    for filename in CONFIG_FILENAMES:
        merged.update(load_mapping(config_dir / filename))
    return merged
