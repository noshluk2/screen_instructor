from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request
from pathlib import Path


THINKING_BLOCK_PATTERN = re.compile(r"<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)


class OllamaClient:
    def __init__(self, host: str, model: str, timeout: int = 120):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout

    def available(self) -> bool:
        try:
            request = urllib.request.Request(f"{self.host}/api/tags", method="GET")
            with urllib.request.urlopen(request, timeout=2) as response:
                return response.status == 200
        except (urllib.error.URLError, TimeoutError):
            return False

    def generate(self, prompt: str, images: list[Path] | None = None) -> str | None:
        payload: dict[str, object] = {"model": self.model, "prompt": prompt, "stream": False, "think": False}
        if images:
            payload["images"] = [
                base64.b64encode(image.read_bytes()).decode("utf-8")
                for image in images
                if image.exists()
            ]
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.host}/api/generate",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            return None
        if not isinstance(result, dict):
            return None
        text = result.get("response")
        return THINKING_BLOCK_PATTERN.sub("", text).strip() if isinstance(text, str) else None
