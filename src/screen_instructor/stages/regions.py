from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from screen_instructor.artifacts import load_frames, load_manifest
from screen_instructor.jsonio import write_jsonl
from screen_instructor.schemas import RegionCrop
from screen_instructor.storage import record_artifact

from .common import StageContext, crop_image, probe_image_dimensions


@dataclass(slots=True)
class RegionTemplate:
    region_type: str
    x_factor: float
    y_factor: float
    w_factor: float
    h_factor: float


REGION_TEMPLATES = [
    RegionTemplate("tabs", 0.0, 0.0, 1.0, 0.09),
    RegionTemplate("sidebar", 0.0, 0.09, 0.18, 0.74),
    RegionTemplate("editor", 0.18, 0.09, 0.82, 0.57),
    RegionTemplate("terminal", 0.18, 0.66, 0.82, 0.34),
    RegionTemplate("visualization", 0.12, 0.1, 0.82, 0.8),
]


def run(context: StageContext) -> dict[str, object]:
    manifest = load_manifest(context.run_paths.manifest_path)
    frames = load_frames(context.run_paths.frame_manifest_path)
    ffmpeg_bin = context.config["pipeline"]["ffmpeg_bin"]
    max_crops = int(context.config["ocr"]["max_crops_per_frame"])

    regions: list[RegionCrop] = []
    regions_by_frame: dict[str, list[RegionCrop]] = {}
    reused_region_count = 0
    region_index = 1
    for frame in frames:
        if frame.duplicate_of and frame.duplicate_of in regions_by_frame:
            reused: list[RegionCrop] = []
            for original in regions_by_frame[frame.duplicate_of]:
                crop_id = f"crop_{region_index:06d}"
                region = RegionCrop(
                    crop_id=crop_id,
                    frame_id=frame.frame_id,
                    frame_path=frame.path,
                    region_type=original.region_type,
                    x=original.x,
                    y=original.y,
                    width=original.width,
                    height=original.height,
                    path=original.path,
                    confidence=0.9,
                    reused_from_crop_id=original.crop_id,
                )
                regions.append(region)
                reused.append(region)
                reused_region_count += 1
                region_index += 1
            regions_by_frame[frame.frame_id] = reused
            continue

        frame_path = Path(frame.path)
        width, height = probe_image_dimensions(frame_path, context.config["pipeline"]["ffprobe_bin"])
        current_regions: list[RegionCrop] = []
        for template in REGION_TEMPLATES[:max_crops]:
            crop_width = max(1, int(width * template.w_factor))
            crop_height = max(1, int(height * template.h_factor))
            x = min(width - crop_width, int(width * template.x_factor))
            y = min(height - crop_height, int(height * template.y_factor))
            crop_id = f"crop_{region_index:06d}"
            crop_path = context.run_paths.crops_dir / frame.frame_id / f"{template.region_type}.png"
            crop_image(frame_path, crop_path, x, y, crop_width, crop_height, ffmpeg_bin)
            region = RegionCrop(
                crop_id=crop_id,
                frame_id=frame.frame_id,
                frame_path=frame.path,
                region_type=template.region_type,
                x=x,
                y=y,
                width=crop_width,
                height=crop_height,
                path=str(crop_path),
                confidence=1.0,
            )
            regions.append(region)
            current_regions.append(region)
            region_index += 1
        regions_by_frame[frame.frame_id] = current_regions

    write_jsonl(context.run_paths.regions_path, [region.to_dict() for region in regions])
    record_artifact(context.database_path, manifest.run_id, "regions", context.run_paths.regions_path)
    return {"region_count": len(regions), "reused_region_count": reused_region_count}
