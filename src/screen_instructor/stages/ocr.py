from __future__ import annotations

from pathlib import Path

from screen_instructor.artifacts import load_frames, load_manifest, load_regions
from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.ocr_engines import PrimaryOCREngine, VerifierOCREngine
from screen_instructor.schemas import OCRBlock
from screen_instructor.storage import record_artifact

from .common import StageContext



def _quality_flags(text: str, confidence: float) -> list[str]:
    flags: list[str] = []
    stripped = text.strip()
    if not stripped:
        flags.append("empty_text")
    if confidence < 0.4:
        flags.append("low_confidence")
    if stripped and len(stripped) <= 2:
        flags.append("very_short_text")
    if stripped:
        suspicious = sum(1 for char in stripped if not (char.isalnum() or char.isspace() or char in "._-:/<>=$()[]{}#,+*'\""))
        if suspicious / max(1, len(stripped)) > 0.25:
            flags.append("suspicious_tokens")
    return flags


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    frames = {frame.frame_id: frame for frame in load_frames(context.run_paths.frame_manifest_path)}
    regions = load_regions(context.run_paths.regions_path)
    enabled_regions = set(context.config["ocr"]["enabled_regions"])
    high_value_regions = set(context.config["ocr"]["high_value_regions"])
    verifier_threshold = float(context.config["ocr"]["verifier_min_confidence"])
    run_verifier = bool(context.config["ocr"]["run_verifier_on_low_confidence"])

    primary = PrimaryOCREngine()
    verifier = VerifierOCREngine()
    blocks: list[OCRBlock] = []
    block_by_crop_id: dict[str, OCRBlock] = {}
    cloned_block_count = 0

    for index, region in enumerate(regions, start=1):
        if region.region_type not in enabled_regions:
            continue
        frame = frames[region.frame_id]
        source_block: OCRBlock | None = None
        if region.reused_from_crop_id:
            source_block = block_by_crop_id.get(region.reused_from_crop_id)
        if source_block is not None:
            block = OCRBlock(
                block_id=f"ocr_{index:06d}",
                frame_id=region.frame_id,
                segment_id=frame.segment_id,
                region_type=region.region_type,
                timestamp=frame.timestamp,
                text=source_block.text,
                confidence=source_block.confidence,
                engine=f"{source_block.engine}:dedupe_clone",
                verifier_used=source_block.verifier_used,
                quality_flags=[*source_block.quality_flags, "cloned_from_duplicate_frame"],
                source_block_id=source_block.block_id,
            )
            blocks.append(block)
            block_by_crop_id[region.crop_id] = block
            cloned_block_count += 1
            continue

        primary_result = primary.recognize(path_from(region.path))
        text = primary_result.text
        confidence = primary_result.confidence
        engine = primary_result.engine
        verifier_used = False

        if (
            run_verifier
            and verifier.available
            and region.region_type in high_value_regions
            and confidence < verifier_threshold
        ):
            verifier_result = verifier.recognize(path_from(region.path))
            if verifier_result.confidence >= confidence or len(verifier_result.text) > len(text):
                text = verifier_result.text
                confidence = verifier_result.confidence
                engine = verifier_result.engine
                verifier_used = True

        cleaned_text = text.strip()
        block = OCRBlock(
            block_id=f"ocr_{index:06d}",
            frame_id=region.frame_id,
            segment_id=frame.segment_id,
            region_type=region.region_type,
            timestamp=frame.timestamp,
            text=cleaned_text,
            confidence=confidence,
            engine=engine,
            verifier_used=verifier_used,
            quality_flags=_quality_flags(cleaned_text, confidence),
        )
        blocks.append(block)
        block_by_crop_id[region.crop_id] = block

    non_empty_blocks = [block for block in blocks if block.text.strip()]
    low_confidence_blocks = [block for block in blocks if "low_confidence" in block.quality_flags]
    suspicious_blocks = [block for block in blocks if "suspicious_tokens" in block.quality_flags]
    region_counts: dict[str, dict[str, int]] = {}
    for block in blocks:
        counts = region_counts.setdefault(block.region_type, {"total": 0, "non_empty": 0, "low_confidence": 0, "suspicious": 0})
        counts["total"] += 1
        if block.text.strip():
            counts["non_empty"] += 1
        if "low_confidence" in block.quality_flags:
            counts["low_confidence"] += 1
        if "suspicious_tokens" in block.quality_flags:
            counts["suspicious"] += 1

    retry_recommendations: list[dict[str, object]] = []
    for region_type, counts in sorted(region_counts.items()):
        total = max(1, counts["total"])
        empty_ratio = 1.0 - (counts["non_empty"] / total)
        low_conf_ratio = counts["low_confidence"] / total
        if region_type in high_value_regions and (empty_ratio > 0.6 or low_conf_ratio > 0.4):
            retry_recommendations.append(
                {
                    "region_type": region_type,
                    "reason": "high empty or low-confidence OCR ratio",
                    "empty_ratio": round(empty_ratio, 3),
                    "low_confidence_ratio": round(low_conf_ratio, 3),
                    "next_action": "retry this region with zoomed crops or an alternate OCR engine",
                }
            )

    quality_gate_status = "pass"
    if retry_recommendations or (blocks and not non_empty_blocks):
        quality_gate_status = "warning"
    quality_report = {
        "run_id": manifest.run_id,
        "ocr_block_count": len(blocks),
        "non_empty_block_count": len(non_empty_blocks),
        "empty_block_count": len(blocks) - len(non_empty_blocks),
        "low_confidence_block_count": len(low_confidence_blocks),
        "suspicious_block_count": len(suspicious_blocks),
        "cloned_block_count": cloned_block_count,
        "average_confidence": round(sum(block.confidence for block in blocks) / len(blocks), 4) if blocks else 0.0,
        "region_quality": region_counts,
        "retry_recommendations": retry_recommendations,
        "quality_gate_status": quality_gate_status,
    }
    write_jsonl(context.run_paths.ocr_path, [block.to_dict() for block in blocks])
    write_json(context.run_paths.ocr_quality_report_path, quality_report)
    record_artifact(context.database_path, manifest.run_id, "ocr", context.run_paths.ocr_path)
    record_artifact(context.database_path, manifest.run_id, "ocr_quality_report", context.run_paths.ocr_quality_report_path)
    return {
        "ocr_block_count": len(blocks),
        "primary_available": primary.available,
        "verifier_available": verifier.available,
        "cloned_block_count": cloned_block_count,
        "quality_gate_status": quality_report["quality_gate_status"],
    }


def path_from(raw_path: str) -> Path:
    return Path(raw_path)
