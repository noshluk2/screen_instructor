from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class OCRResult:
    text: str
    confidence: float
    engine: str


class PrimaryOCREngine:
    def __init__(self) -> None:
        self._ocr = None
        self._available = find_spec("paddleocr") is not None
        self._failed_reason: str | None = None

    @property
    def available(self) -> bool:
        return self._available

    def recognize(self, image_path: Path) -> OCRResult:
        if not self._available:
            return OCRResult(text="", confidence=0.0, engine="unavailable")
        if self._failed_reason is not None:
            return OCRResult(text="", confidence=0.0, engine=f"paddleocr_error:{self._failed_reason}")
        if self._ocr is None:
            from paddleocr import PaddleOCR  # type: ignore

            try:
                self._ocr = PaddleOCR(use_textline_orientation=True, lang="en")
            except TypeError:
                self._ocr = PaddleOCR(use_angle_cls=True, lang="en")
        try:
            if hasattr(self._ocr, "predict"):
                raw = self._ocr.predict(str(image_path))
            else:
                raw = self._ocr.ocr(str(image_path), cls=True)
        except TypeError:
            raw = self._ocr.ocr(str(image_path))
        except Exception as exc:  # pragma: no cover - depends on local Paddle runtime
            self._failed_reason = exc.__class__.__name__
            return OCRResult(text="", confidence=0.0, engine=f"paddleocr_error:{self._failed_reason}")

        lines, confidences = _extract_paddle_text(raw)
        average = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(text="\n".join(lines).strip(), confidence=average, engine="paddleocr")


class VerifierOCREngine:
    def __init__(self) -> None:
        self._model = None
        self._available = find_spec("doctr") is not None
        self._device = "cpu"

    @property
    def available(self) -> bool:
        return self._available

    def recognize(self, image_path: Path) -> OCRResult:
        if not self._available:
            return OCRResult(text="", confidence=0.0, engine="unavailable")
        if self._model is None:
            from doctr.io import DocumentFile  # type: ignore
            from doctr.models import ocr_predictor  # type: ignore

            self._document_file = DocumentFile
            self._model = ocr_predictor(pretrained=True)
            try:
                import torch  # type: ignore

                if torch.cuda.is_available():
                    self._model = self._model.to("cuda")
                    self._device = "cuda"
            except Exception:
                self._device = "cpu"
        document = self._document_file.from_images(str(image_path))
        result = self._model(document)
        text = result.render()
        words = [word.confidence for page in result.pages for block in page.blocks for line in block.lines for word in line.words]
        average = sum(words) / len(words) if words else 0.0
        return OCRResult(text=text.strip(), confidence=average, engine=f"doctr_{self._device}")


def _extract_paddle_text(raw: Any) -> tuple[list[str], list[float]]:
    lines: list[str] = []
    confidences: list[float] = []
    seen: set[str] = set()

    def append(text: Any, score: Any = 0.0) -> None:
        if not text:
            return
        normalized = str(text).strip()
        if not normalized or normalized in seen:
            return
        seen.add(normalized)
        lines.append(normalized)
        try:
            confidences.append(float(score))
        except (TypeError, ValueError):
            confidences.append(0.0)

    def as_mapping(value: Any) -> Any:
        if isinstance(value, dict):
            return value
        to_dict = getattr(value, "to_dict", None)
        if callable(to_dict):
            try:
                return to_dict()
            except Exception:
                return value
        json_value = getattr(value, "json", None)
        if callable(json_value):
            try:
                return json_value()
            except Exception:
                return value
        if isinstance(json_value, dict):
            return json_value
        return value

    def walk(value: Any) -> None:
        value = as_mapping(value)
        if isinstance(value, dict):
            rec_texts = value.get("rec_texts")
            if isinstance(rec_texts, list):
                rec_scores = value.get("rec_scores") or []
                for index, text in enumerate(rec_texts):
                    score = rec_scores[index] if index < len(rec_scores) else 0.0
                    append(text, score)
                return
            text = value.get("text") or value.get("transcription")
            if text:
                append(text, value.get("confidence", value.get("score", 0.0)))
            for nested in value.values():
                walk(nested)
            return
        if isinstance(value, (list, tuple)):
            if len(value) >= 2 and isinstance(value[1], (list, tuple)) and value[1] and isinstance(value[1][0], str):
                score = value[1][1] if len(value[1]) > 1 else 0.0
                append(value[1][0], score)
                return
            for nested in value:
                walk(nested)

    walk(raw)
    return lines, confidences
