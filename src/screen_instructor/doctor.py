from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class DoctorCheck:
    name: str
    status: str
    message: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _status_from_checks(checks: list[DoctorCheck]) -> str:
    if any(check.status == "fail" for check in checks):
        return "fail"
    if any(check.status == "warn" for check in checks):
        return "partial"
    return "pass"


def _command_version(command: str, args: list[str]) -> DoctorCheck:
    path = shutil.which(command)
    if path is None:
        return DoctorCheck(command, "fail", f"{command} was not found on PATH.", {})
    try:
        completed = subprocess.run(
            [command, *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except Exception as exc:  # pragma: no cover - defensive subprocess boundary
        return DoctorCheck(command, "warn", f"{command} exists but could not be executed: {exc}", {"path": path})
    first_line = (completed.stdout or completed.stderr).splitlines()
    return DoctorCheck(
        command,
        "pass" if completed.returncode == 0 else "warn",
        first_line[0] if first_line else f"{command} found.",
        {"path": path, "returncode": completed.returncode},
    )


def _python_packages(packages: list[str]) -> DoctorCheck:
    found = {package: importlib.util.find_spec(package) is not None for package in packages}
    missing = [package for package, available in found.items() if not available]
    status = "pass" if not missing else "warn"
    message = "All optional Python packages are importable." if not missing else f"Missing optional packages: {', '.join(missing)}"
    return DoctorCheck("python_packages", status, message, found)


def _ollama_models(config: dict[str, Any]) -> DoctorCheck:
    if shutil.which("ollama") is None:
        return DoctorCheck("ollama_models", "warn", "ollama was not found on PATH.", {})
    try:
        completed = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except Exception as exc:  # pragma: no cover - defensive subprocess boundary
        return DoctorCheck("ollama_models", "warn", f"Unable to list Ollama models: {exc}", {})

    installed: set[str] = set()
    for line in completed.stdout.splitlines()[1:]:
        parts = line.split()
        if parts:
            installed.add(parts[0])

    models = config.get("models", {})
    required = [
        models.get("vision_model"),
        models.get("text_model"),
        models.get("embedding_model"),
    ]
    required_names = [model for model in required if isinstance(model, str) and model]
    missing = [model for model in required_names if model not in installed and f"{model}:latest" not in installed]
    details = {
        "installed": sorted(installed),
        "required": required_names,
        "returncode": completed.returncode,
    }
    if completed.returncode != 0:
        return DoctorCheck("ollama_models", "warn", "ollama list did not complete successfully.", details)
    if missing:
        return DoctorCheck("ollama_models", "warn", f"Missing Ollama models: {', '.join(missing)}", details)
    return DoctorCheck("ollama_models", "pass", "Required Ollama models are installed.", details)


def _torch_cuda() -> DoctorCheck:
    if importlib.util.find_spec("torch") is None:
        return DoctorCheck("torch_cuda", "warn", "PyTorch is not installed in this Python environment.", {})
    try:
        import torch  # type: ignore

        cuda_available = bool(torch.cuda.is_available())
        details: dict[str, Any] = {
            "torch_version": torch.__version__,
            "cuda_available": cuda_available,
        }
        if cuda_available:
            details["device_name"] = torch.cuda.get_device_name(0)
            details["device_capability"] = torch.cuda.get_device_capability(0)
        return DoctorCheck(
            "torch_cuda",
            "pass" if cuda_available else "warn",
            "PyTorch can access CUDA." if cuda_available else "PyTorch is installed but CUDA is not available.",
            details,
        )
    except Exception as exc:  # pragma: no cover - defensive import boundary
        return DoctorCheck("torch_cuda", "warn", f"Unable to inspect PyTorch CUDA: {exc}", {})


def _nvidia_smi() -> DoctorCheck:
    if shutil.which("nvidia-smi") is None:
        return DoctorCheck("nvidia_smi", "warn", "nvidia-smi was not found.", {})
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except Exception as exc:  # pragma: no cover - defensive subprocess boundary
        return DoctorCheck("nvidia_smi", "warn", f"Unable to execute nvidia-smi: {exc}", {})
    output = completed.stdout.strip()
    return DoctorCheck(
        "nvidia_smi",
        "pass" if completed.returncode == 0 and output else "warn",
        output or "nvidia-smi returned no GPU details.",
        {"returncode": completed.returncode},
    )


def _disk_space(repo_root: Path) -> DoctorCheck:
    usage = shutil.disk_usage(repo_root)
    free_gb = usage.free / (1024**3)
    status = "pass" if free_gb >= 20 else "warn"
    return DoctorCheck(
        "disk_space",
        status,
        f"{free_gb:.1f} GiB free under {repo_root}",
        {
            "total_gib": round(usage.total / (1024**3), 2),
            "used_gib": round(usage.used / (1024**3), 2),
            "free_gib": round(free_gb, 2),
        },
    )


def _qwen_voice(repo_root: Path, config: dict[str, Any]) -> DoctorCheck:
    voice = config.get("voice", {})
    python_bin = repo_root / voice.get("python_bin", "")
    model_dir = repo_root / voice.get("model_dir", "")
    tokenizer_dir = repo_root / voice.get("tokenizer_dir", "")
    ref_audio = repo_root / voice.get("default_ref_audio", "")
    ref_text = repo_root / voice.get("default_ref_text", "")

    details = {
        "python_bin": str(python_bin),
        "python_exists": python_bin.exists(),
        "model_dir": str(model_dir),
        "model_exists": model_dir.exists(),
        "tokenizer_dir": str(tokenizer_dir),
        "tokenizer_exists": tokenizer_dir.exists(),
        "default_ref_audio": str(ref_audio),
        "default_ref_audio_exists": ref_audio.exists(),
        "default_ref_text": str(ref_text),
        "default_ref_text_exists": ref_text.exists(),
    }
    required_missing = [
        key
        for key in ("python_exists", "model_exists", "tokenizer_exists")
        if not details[key]
    ]
    if required_missing:
        return DoctorCheck("qwen3_voice", "warn", "Qwen3 voice environment is incomplete.", details)

    code = (
        "import importlib.util as u, json; "
        "mods=['qwen_tts','torch','soundfile','transformers','accelerate']; "
        "found={m: u.find_spec(m) is not None for m in mods}; "
        "import torch; "
        "found['cuda_available']=bool(torch.cuda.is_available()); "
        "found['device_name']=torch.cuda.get_device_name(0) if torch.cuda.is_available() else ''; "
        "print(json.dumps(found, sort_keys=True))"
    )
    try:
        completed = subprocess.run(
            [str(python_bin), "-c", code],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except Exception as exc:  # pragma: no cover - defensive subprocess boundary
        details["probe_error"] = str(exc)
        return DoctorCheck("qwen3_voice", "warn", f"Could not probe Qwen3 voice environment: {exc}", details)

    details["probe_returncode"] = completed.returncode
    if completed.stdout.strip():
        try:
            details["probe"] = json.loads(completed.stdout)
        except json.JSONDecodeError:
            details["probe_stdout"] = completed.stdout.strip()
    if completed.stderr.strip():
        details["probe_stderr"] = completed.stderr.strip()[-1000:]

    probe = details.get("probe", {})
    missing_mods = [
        name
        for name in ("qwen_tts", "torch", "soundfile", "transformers", "accelerate")
        if isinstance(probe, dict) and not probe.get(name)
    ]
    cuda_ok = isinstance(probe, dict) and bool(probe.get("cuda_available"))
    if completed.returncode == 0 and not missing_mods and cuda_ok:
        if ref_audio.exists() and ref_text.exists():
            return DoctorCheck("qwen3_voice", "pass", "Qwen3 voice environment can use CUDA. Reference voice files are present.", details)
        return DoctorCheck(
            "qwen3_voice",
            "warn",
            "Qwen3 voice environment can use CUDA, but default reference voice files are not complete.",
            details,
        )
    return DoctorCheck("qwen3_voice", "warn", "Qwen3 voice environment exists but is not fully ready.", details)


def run_doctor(repo_root: Path, config: dict[str, Any]) -> dict[str, Any]:
    checks = [
        DoctorCheck(
            "python",
            "pass" if sys.version_info >= (3, 12) else "fail",
            sys.version.replace("\n", " "),
            {"executable": sys.executable},
        ),
        _command_version("ffmpeg", ["-version"]),
        _command_version("ffprobe", ["-version"]),
        _command_version(str(config.get("ros", {}).get("ros2_bin", "ros2")), ["--help"]),
        _nvidia_smi(),
        _torch_cuda(),
        _python_packages(
            [
                "scenedetect",
                "ollama",
                "paddle",
                "paddleocr",
                "doctr",
                "chromadb",
                "sentence_transformers",
                "faiss",
                "cv2",
                "PIL",
                "soundfile",
                "yaml",
            ]
        ),
        _ollama_models(config),
        _qwen_voice(repo_root, config),
        _disk_space(repo_root),
    ]
    return {
        "status": _status_from_checks(checks),
        "repo_root": str(repo_root),
        "checks": [check.to_dict() for check in checks],
    }
