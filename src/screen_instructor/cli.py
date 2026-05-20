from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from screen_instructor.config import load_all_configs
from screen_instructor.doctor import run_doctor
from screen_instructor.jsonio import read_json
from screen_instructor.paths import discover_repo_root
from screen_instructor.pipeline import DEBUG_STAGE_ORDER, PIPELINE_ORDER, STAGE_ARTIFACTS, build_context, run_full_pipeline, run_stage
from screen_instructor.stages.common import SourceInputs, StageContext
from screen_instructor.utils import make_run_id


STAGE_COMPONENT_LABELS = {
    "ingest": "Components 01-02 - input intake and media normalization",
    "segment": "Component 03 - timeline segmentation",
    "sample": "Component 04 - adaptive frame sampling",
    "regions": "Component 05 - screen region extraction",
    "ocr": "Component 05 - OCR and visual text extraction",
    "classify": "Component 07 - screen state classification",
    "changes": "Component 08 - visual change detection",
    "events": "Components 06/08 - video context and event detection",
    "timeline": "Component 09 - lecture evidence timeline",
    "concepts": "Component 10 - concept detection",
    "plan": "Components 11-12 - lecture and video-control planning",
    "script": "Components 13-14 - script and concept explanations",
    "graph": "Component 09 - evidence graph",
    "write": "Component 16 - teaching artifact writeout",
    "voice": "Component 17 - voice script preparation",
    "assemble": "Component 18 - video and audio assembly",
    "evaluate": "Component 16 - quality evaluation",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="screen-instructor", description="Local tutorial understanding pipeline.")
    parser.add_argument("--repo-root", default=".", help="Repository root. Defaults to the current directory.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("doctor", help="Check local setup for video, ROS2, GPU, OCR/VLM, and voice cloning.")

    ingest_like = ("ingest", "run")
    for command in (*PIPELINE_ORDER, *DEBUG_STAGE_ORDER, "run", "review"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--run-id", default=None, help="Existing or new run identifier.")
        if command in ingest_like:
            subparser.add_argument("--video", required=True, help="Path to the input video.")
        if command in {"collect_sources", "voice"}:
            _add_source_arguments(subparser)
        if command in {"run"}:
            _add_voice_reference_arguments(subparser)
            _add_pipeline_control_arguments(subparser)
        if command in {"run", "voice"}:
            _add_voice_generation_flag(subparser)
        if command == "run":
            subparser.add_argument("--print-summary", action="store_true", help="Print stage results as JSON.")

    lecture_parser = subparsers.add_parser(
        "lecture",
        help="Generate a complete lecture video from one screen recording with readable progress logs.",
    )
    lecture_parser.add_argument("video", help="Path to the input screen recording.")
    lecture_parser.add_argument("--run-id", default=None, help="Existing or new run identifier.")
    _add_voice_reference_arguments(lecture_parser)
    _add_voice_generation_flag(lecture_parser)
    _add_pipeline_control_arguments(lecture_parser)
    lecture_parser.add_argument("--print-summary", action="store_true", help="Print stage results as JSON.")
    return parser


def _add_voice_reference_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--voice-ref-audio", default=None, help="Optional reference voice audio for narration.")
    parser.add_argument("--voice-ref-text", default=None, help="Optional exact transcript for the reference voice audio.")


def _add_voice_generation_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--generate-voice",
        action="store_true",
        help="Run the local TTS generator and create per-block audio plus audio/narration.wav before assembling the lecture.",
    )


def _add_pipeline_control_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--resume", action="store_true", help="Resume from existing artifacts and reuse cached stages when possible.")
    parser.add_argument("--from-stage", choices=PIPELINE_ORDER, default=None, help="Start the pipeline at this stage.")
    parser.add_argument("--to-stage", choices=PIPELINE_ORDER, default=None, help="Stop the pipeline after this stage.")
    parser.add_argument("--only-stage", choices=PIPELINE_ORDER, action="append", default=None, help="Run only this stage. Can be provided multiple times.")
    parser.add_argument("--force-stage", choices=PIPELINE_ORDER, action="append", default=None, help="Ignore the stage cache for this stage. Can be provided multiple times.")


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace-folder", default=None, help="Optional ROS2 workspace folder for source analysis.")
    parser.add_argument("--terminal-log", default=None, help="Optional terminal log file to parse.")
    parser.add_argument("--course-outline", default=None, help="Optional course outline Markdown/text file.")
    parser.add_argument("--rosbag", default=None, help="Optional rosbag directory or file.")
    parser.add_argument("--rviz-config", default=None, help="Optional RViz .rviz config file.")
    parser.add_argument("--gazebo-log", default=None, help="Optional Gazebo log file.")
    _add_voice_reference_arguments(parser)


def _optional_path(value: str | None) -> Path | None:
    return Path(value).resolve() if value else None


def _source_inputs_from_args(args: argparse.Namespace) -> SourceInputs:
    return SourceInputs(
        workspace_folder=_optional_path(getattr(args, "workspace_folder", None)),
        terminal_log=_optional_path(getattr(args, "terminal_log", None)),
        course_outline=_optional_path(getattr(args, "course_outline", None)),
        rosbag=_optional_path(getattr(args, "rosbag", None)),
        rviz_config=_optional_path(getattr(args, "rviz_config", None)),
        gazebo_log=_optional_path(getattr(args, "gazebo_log", None)),
        voice_ref_audio=_optional_path(getattr(args, "voice_ref_audio", None)),
        voice_ref_text=_optional_path(getattr(args, "voice_ref_text", None)),
        generate_voice=bool(getattr(args, "generate_voice", False)),
    )


def _resolve_run_id(command: str, requested_run_id: str | None, default_prefix: str) -> str:
    if requested_run_id:
        return requested_run_id
    if command in {"ingest", "run", "lecture"}:
        return make_run_id(default_prefix)
    raise ValueError(f"{command} requires --run-id when reusing an existing run.")


def _display_path(path: Path, repo_root: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(repo_root))
    except ValueError:
        return str(resolved)


def _load_stage_entry(context: StageContext, stage_name: str) -> dict[str, Any]:
    if not context.run_paths.stage_summary_path.exists():
        return {}
    payload = read_json(context.run_paths.stage_summary_path)
    if not isinstance(payload, dict):
        return {}
    stages = payload.get("stages", {})
    if not isinstance(stages, dict):
        return {}
    entry = stages.get(stage_name, {})
    return entry if isinstance(entry, dict) else {}


def _stage_output_paths(context: StageContext, stage_name: str, repo_root: Path) -> list[str]:
    paths: list[str] = []
    for attribute in STAGE_ARTIFACTS.get(stage_name, ()):
        path = getattr(context.run_paths, attribute)
        if path.exists():
            paths.append(_display_path(path, repo_root))
    return paths


def _component_output_paths(context: StageContext, stage_name: str, repo_root: Path) -> list[str]:
    if not context.run_paths.component_summary_path.exists():
        return []
    payload = read_json(context.run_paths.component_summary_path)
    if not isinstance(payload, dict):
        return []
    components = payload.get("components", {})
    if not isinstance(components, dict):
        return []
    outputs: list[tuple[int, str]] = []
    for record in components.values():
        if not isinstance(record, dict):
            continue
        component_stage = str(record.get("stage", ""))
        stage_names = {item.strip() for item in component_stage.split("/") if item.strip()}
        if stage_name not in stage_names:
            continue
        output_path = record.get("output_path")
        if not output_path:
            continue
        path = Path(str(output_path))
        if path.exists():
            outputs.append((int(record.get("order", 0)), _display_path(path, repo_root)))
    return [path for _, path in sorted(outputs)]


def _format_outputs(paths: list[str], limit: int = 4) -> str:
    if not paths:
        return "none yet"
    visible = paths[:limit]
    suffix = f", +{len(paths) - limit} more" if len(paths) > limit else ""
    return ", ".join(visible) + suffix


def _print_stage_complete(context: StageContext, stage_name: str, result: dict[str, object], repo_root: Path) -> None:
    entry = _load_stage_entry(context, stage_name)
    status = str(entry.get("status") or ("cached" if result.get("cache_hit") else "completed"))
    duration = entry.get("duration_sec")
    duration_text = f" in {duration}s" if isinstance(duration, (int, float)) else ""
    log_path = Path(str(entry.get("log_path") or context.run_paths.logs_dir / f"{stage_name}.log"))
    output_paths = _stage_output_paths(context, stage_name, repo_root)
    component_outputs = _component_output_paths(context, stage_name, repo_root)

    print(f"   Completed {stage_name}: {status}{duration_text}")
    print(f"   Log: {_display_path(log_path, repo_root)}")
    print(f"   Outputs: {_format_outputs(output_paths)}")
    if component_outputs:
        print(f"   Component outputs: {_format_outputs(component_outputs)}")


def _audio_description(render_manifest: dict[str, Any]) -> str:
    strategy = render_manifest.get("audio_strategy")
    if strategy == "edit_plan_generated_blocks":
        return "timeline-directed edit plan with per-block generated narration"
    if strategy == "generated_narration":
        return "generated narration audio"
    if strategy == "source_video_audio":
        return "original video audio preserved because generated narration was not available"
    if strategy == "video_only":
        return "video-only output because neither generated narration nor source audio was available"
    return "audio strategy unknown"


def _selected_pipeline_stages(args: argparse.Namespace) -> tuple[str, ...]:
    only_stages = tuple(getattr(args, "only_stage", None) or ())
    if only_stages:
        return only_stages
    start_index = 0
    end_index = len(PIPELINE_ORDER) - 1
    from_stage = getattr(args, "from_stage", None)
    to_stage = getattr(args, "to_stage", None)
    if from_stage:
        start_index = PIPELINE_ORDER.index(from_stage)
    if to_stage:
        end_index = PIPELINE_ORDER.index(to_stage)
    if start_index > end_index:
        raise ValueError("--from-stage must come before or equal --to-stage.")
    return PIPELINE_ORDER[start_index : end_index + 1]


def _forced_stages(args: argparse.Namespace) -> set[str]:
    return set(getattr(args, "force_stage", None) or ())


def _print_final_ready(context: StageContext, repo_root: Path) -> None:
    render_manifest: dict[str, Any] = {}
    if context.run_paths.render_manifest_path.exists():
        payload = read_json(context.run_paths.render_manifest_path)
        if isinstance(payload, dict):
            render_manifest = payload

    narration_manifest: dict[str, Any] = {}
    if context.run_paths.narration_manifest_path.exists():
        payload = read_json(context.run_paths.narration_manifest_path)
        if isinstance(payload, dict):
            narration_manifest = payload

    final_lecture = Path(str(render_manifest.get("final_lecture_path") or context.run_paths.final_lecture_path))
    print("")
    if final_lecture.exists():
        print(f"Your video is ready: {_display_path(final_lecture, repo_root)}")
    else:
        print(f"Pipeline completed, but final video was not created: {_display_path(final_lecture, repo_root)}")
    print(f"Audio: {_audio_description(render_manifest)}")
    if render_manifest.get("audio_strategy") != "generated_narration" and narration_manifest:
        blocked_reasons = narration_manifest.get("blocked_reasons")
        status = narration_manifest.get("status")
        if isinstance(blocked_reasons, list) and blocked_reasons:
            print(f"Generated narration: {status} - {'; '.join(str(reason) for reason in blocked_reasons)}")
        elif status in {"ready", "not_requested"}:
            print("Generated narration: prepared but not synthesized; rerun with --generate-voice and voice references.")
    print(f"Lecture script and explanations: {_display_path(context.run_paths.lecture_ready_transcript_path, repo_root)}")
    print(f"Stage logs: {_display_path(context.run_paths.logs_dir, repo_root)}")
    print(f"Stage summary: {_display_path(context.run_paths.stage_summary_path, repo_root)}")
    print(f"Component summary: {_display_path(context.run_paths.component_summary_path, repo_root)}")


def _run_pipeline_with_progress(
    context: StageContext,
    video_path: Path,
    repo_root: Path,
    stages: tuple[str, ...] = PIPELINE_ORDER,
    force_stages: set[str] | None = None,
) -> dict[str, dict[str, object]]:
    print(f"Run: {context.run_paths.run_id}")
    print(f"Input video: {_display_path(video_path, repo_root)}")
    print(f"Workspace: {_display_path(context.run_paths.run_dir, repo_root)}")
    print(f"Logs: {_display_path(context.run_paths.logs_dir, repo_root)}")
    print("")

    results: dict[str, dict[str, object]] = {}
    forced = force_stages or set()
    total = len(stages)
    for index, stage_name in enumerate(stages, start=1):
        label = STAGE_COMPONENT_LABELS.get(stage_name, stage_name)
        print(f"[{index:02d}/{total:02d}] Executing {stage_name}: {label}")
        try:
            result = run_stage(
                context,
                stage_name,
                video_path if stage_name == "ingest" else None,
                force=stage_name in forced,
            )
        except Exception:
            print(f"   Failed {stage_name}. Check log: {_display_path(context.run_paths.logs_dir / f'{stage_name}.log', repo_root)}")
            raise
        results[stage_name] = result
        _print_stage_complete(context, stage_name, result, repo_root)
        print("")

    _print_final_ready(context, repo_root)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    discovered_root = discover_repo_root(repo_root)
    config = load_all_configs(discovered_root)
    if args.command == "doctor":
        print(json.dumps(run_doctor(discovered_root, config), indent=2, sort_keys=True))
        return 0

    default_prefix = config["pipeline"]["default_run_prefix"]

    run_id = _resolve_run_id(args.command, args.run_id, default_prefix)
    context = build_context(discovered_root, run_id=run_id, source_inputs=_source_inputs_from_args(args))

    if args.command in {"run", "lecture"}:
        video_path = Path(args.video).resolve()
        stages = _selected_pipeline_stages(args)
        force_stages = _forced_stages(args)
        results = (
            run_full_pipeline(context, video_path, stages=stages, force_stages=force_stages)
            if args.print_summary
            else _run_pipeline_with_progress(context, video_path, discovered_root, stages=stages, force_stages=force_stages)
        )
        if args.print_summary:
            print(json.dumps(results, indent=2, sort_keys=True))
        return 0

    result = run_stage(
        context,
        args.command,
        Path(args.video).resolve() if hasattr(args, "video") and args.video else None,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
