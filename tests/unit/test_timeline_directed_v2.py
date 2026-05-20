from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from screen_instructor.jsonio import write_json, write_jsonl
from screen_instructor.pipeline import build_context, run_stage
from screen_instructor.stages import assemble as assemble_stage
from screen_instructor.stages import script as script_stage
from screen_instructor.stages import voice as voice_stage
from screen_instructor.stages.common import SourceInputs


class TimelineDirectedV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.run_id = "utest_timeline_directed_v2"
        self.context = build_context(ROOT, self.run_id)
        if self.context.run_paths.run_dir.exists():
            shutil.rmtree(self.context.run_paths.run_dir)
        self.context = build_context(ROOT, self.run_id)
        self.video_path = ROOT / "data" / "test_videos" / "utest_timeline_directed_v2.mp4"
        self.video_path.parent.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        if self.context.run_paths.run_dir.exists():
            shutil.rmtree(self.context.run_paths.run_dir)
        if self.video_path.exists():
            self.video_path.unlink()

    def _write_manifest(self, duration: float = 2.0, width: int = 320, height: int = 180) -> None:
        write_json(
            self.context.run_paths.manifest_path,
            {
                "run_id": self.run_id,
                "video_id": "utest_video",
                "source_video_path": str(self.video_path),
                "fps": 10.0,
                "width": width,
                "height": height,
                "duration_sec": duration,
                "frame_count": int(duration * 10),
                "has_audio": False,
                "created_at": "2026-05-20T00:00:00+00:00",
                "notes": [],
                "video_fingerprint": "utest",
                "media_manifest_path": None,
                "source_audio_manifest_path": None,
            },
        )

    def _create_video(self, duration: float = 2.0) -> None:
        command = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size=320x180:rate=10:duration={duration}",
            "-pix_fmt",
            "yuv420p",
            str(self.video_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    def _create_wav(self, path: Path, duration: float) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration}",
            "-c:a",
            "pcm_s16le",
            str(path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    def _write_script_inputs(self) -> None:
        self._write_manifest(duration=20.0)
        frame_a = self.context.run_paths.frames_dir / "frame_00001.png"
        frame_b = self.context.run_paths.frames_dir / "frame_00002.png"
        script_stage._write_plain_png(frame_a, width=320, height=180)
        script_stage._write_plain_png(frame_b, width=320, height=180, rgb=(230, 245, 255))
        write_jsonl(
            self.context.run_paths.frame_manifest_path,
            [
                {
                    "frame_id": "frame_00001",
                    "timestamp": 8.0,
                    "path": str(frame_a),
                    "segment_id": "seg_00001",
                    "screen_type_hint": "editor",
                },
                {
                    "frame_id": "frame_00002",
                    "timestamp": 10.2,
                    "path": str(frame_b),
                    "segment_id": "seg_00001",
                    "screen_type_hint": "editor",
                },
            ],
        )
        write_jsonl(
            self.context.run_paths.lecture_timeline_path,
            [
                {
                    "event_id": "tl_00001",
                    "start_time": 10.0,
                    "end_time": 14.0,
                    "event_type": "edit_urdf_model",
                    "active_app": "VS Code",
                    "title": "Add origin to a joint",
                    "visual_summary": "The URDF joint origin is visible.",
                    "ocr_text": ["<joint name=\"wheel_joint\"><origin xyz=\"0 0 0\" rpy=\"0 0 0\"/>"],
                    "terminal_context": [],
                    "code_context": [],
                    "ros_context": {},
                    "teaching_intent": "Explain the origin before editing the joint.",
                    "confidence": 0.9,
                    "evidence": [{"kind": "event", "path": "events.jsonl"}],
                    "uncertainties": [],
                }
            ],
        )
        write_jsonl(
            self.context.run_paths.concept_requests_path,
            [
                {
                    "request_id": "concept_00001",
                    "concept_key": "coordinate_frames_origin",
                    "concept": "Coordinate frames and origin xyz/rpy",
                    "first_event_id": "tl_00001",
                    "start_time": 10.0,
                    "end_time": 14.0,
                    "trigger_text": "origin xyz rpy",
                    "explanation_goal": "Explain how xyz and rpy place robot parts in 3D space.",
                    "priority": "high",
                    "insertion_policy": "pause_before_event",
                    "prerequisites": [],
                    "evidence": [{"kind": "event", "path": "events.jsonl"}],
                    "status": "requested",
                    "already_explained": False,
                }
            ],
        )
        write_json(
            self.context.run_paths.lecture_plan_path,
            {
                "run_id": self.run_id,
                "sections": [
                    {
                        "section_id": "plan_00001",
                        "start_time": 10.0,
                        "end_time": 14.0,
                        "title": "Explain The URDF Edit",
                        "event_ids": ["tl_00001"],
                        "pre_roll_concepts": ["coordinate_frames_origin"],
                        "inline_concepts": [],
                        "teaching_goal": "Explain coordinate frames, then continue the URDF edit.",
                        "video_action": "pause_then_explain",
                        "voice_style": "slow beginner explanation before describing the screen action",
                        "target_duration_sec": 12.0,
                        "evidence": [],
                    }
                ],
                "video_control_timeline": [],
            },
        )

    def test_script_generates_edit_plan_blocks_and_visual_assets(self) -> None:
        self._write_script_inputs()
        result = script_stage.run(self.context)
        self.assertEqual(result["edit_plan_block_count"], 2)
        edit_plan = json.loads(self.context.run_paths.lecture_edit_plan_path.read_text(encoding="utf-8"))
        blocks = edit_plan["blocks"]
        self.assertEqual([block["block_type"] for block in blocks], ["concept_insert", "walkthrough"])
        self.assertEqual(blocks[0]["concept_ids"], ["coordinate_frames_origin"])
        self.assertEqual(blocks[0]["hold_frame_id"], "frame_00002")
        self.assertTrue((self.context.run_paths.run_dir / blocks[0]["visual_asset_path"]).exists())
        self.assertTrue((self.context.run_paths.run_dir / blocks[0]["visual_source_path"]).exists())
        self.assertTrue((self.context.run_paths.run_dir / blocks[0]["narration_text_path"]).exists())

    def test_voice_manifest_maps_edit_blocks_to_block_audio_paths(self) -> None:
        self._write_script_inputs()
        script_stage.run(self.context)
        result = voice_stage.run(self.context)
        self.assertTrue(result["using_edit_plan_blocks"])
        manifest = json.loads(self.context.run_paths.narration_manifest_path.read_text(encoding="utf-8"))
        self.assertTrue(manifest["using_edit_plan_blocks"])
        self.assertEqual(manifest["chunks"][0]["block_id"], "block_00001")
        self.assertTrue(manifest["chunks"][0]["audio_path"].endswith("audio/blocks/block_00001.wav"))

    def _write_manual_edit_plan(self, include_audio: bool = True) -> None:
        self._create_video(duration=2.0)
        self._write_manifest(duration=2.0)
        visual_path = self.context.run_paths.visuals_dir / "manual_concept.png"
        script_stage._write_plain_png(visual_path, width=320, height=180)
        text_a = self.context.run_paths.audio_blocks_dir / "block_00001.txt"
        text_b = self.context.run_paths.audio_blocks_dir / "block_00002.txt"
        text_a.write_text("Walk through the visible source clip.\n", encoding="utf-8")
        text_b.write_text("Pause and explain the coordinate frame.\n", encoding="utf-8")
        if include_audio:
            self._create_wav(self.context.run_paths.audio_blocks_dir / "block_00001.wav", 1.2)
            self._create_wav(self.context.run_paths.audio_blocks_dir / "block_00002.wav", 0.4)
        write_jsonl(
            self.context.run_paths.concept_requests_path,
            [
                {
                    "request_id": "concept_00001",
                    "concept_key": "coordinate_frames_origin",
                    "concept": "Coordinate frames and origin xyz/rpy",
                    "first_event_id": "tl_00001",
                    "start_time": 0.5,
                    "end_time": 1.0,
                    "trigger_text": "origin",
                    "explanation_goal": "Explain coordinate frames.",
                    "priority": "high",
                    "insertion_policy": "pause_before_event",
                    "prerequisites": [],
                    "evidence": [],
                    "status": "requested",
                    "already_explained": False,
                }
            ],
        )
        write_json(
            self.context.run_paths.lecture_edit_plan_path,
            {
                "run_id": self.run_id,
                "version": 2,
                "strategy": "timeline_directed_lecture_reconstruction_mvp",
                "block_count": 2,
                "estimated_output_duration_sec": 1.6,
                "blocks": [
                    {
                        "block_id": "block_00001",
                        "block_type": "walkthrough",
                        "source_time": None,
                        "source_start": 0.0,
                        "source_end": 0.5,
                        "output_duration_sec": 1.2,
                        "hold_frame_id": None,
                        "hold_frame_path": None,
                        "visual_asset_path": None,
                        "visual_source_path": None,
                        "narration_text_path": "audio/blocks/block_00001.txt",
                        "narration_audio_path": "audio/blocks/block_00001.wav",
                        "resume_source_time": 0.5,
                        "script_chunk_id": "block_00001",
                        "segment_id": "lesson_seg_00001",
                        "title": "Walkthrough",
                        "concept_ids": [],
                        "event_ids": ["tl_00001"],
                        "voice_style": "clear lecture voice",
                        "source_insertion_policy": None,
                        "visual_template_key": None,
                        "visual_is_generic": False,
                        "measured_audio_duration_sec": None,
                    },
                    {
                        "block_id": "block_00002",
                        "block_type": "concept_insert",
                        "source_time": 0.5,
                        "source_start": None,
                        "source_end": None,
                        "output_duration_sec": 0.4,
                        "hold_frame_id": None,
                        "hold_frame_path": None,
                        "visual_asset_path": "visuals/manual_concept.png",
                        "visual_source_path": None,
                        "narration_text_path": "audio/blocks/block_00002.txt",
                        "narration_audio_path": "audio/blocks/block_00002.wav",
                        "resume_source_time": 0.5,
                        "script_chunk_id": "block_00002",
                        "segment_id": "lesson_seg_00002",
                        "title": "Concept",
                        "concept_ids": ["coordinate_frames_origin"],
                        "event_ids": ["tl_00001"],
                        "voice_style": "slow beginner concept explanation",
                        "source_insertion_policy": "pause_before_event",
                        "visual_template_key": "coordinate_frames_origin",
                        "visual_is_generic": False,
                        "measured_audio_duration_sec": None,
                    },
                ],
            },
        )

    def test_assembly_renders_edit_plan_and_pads_within_walkthrough_block(self) -> None:
        self._write_manual_edit_plan(include_audio=True)
        result = run_stage(self.context, "assemble")
        self.assertEqual(result["audio_strategy"], "edit_plan_generated_blocks")
        render_manifest = json.loads(self.context.run_paths.render_manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(render_manifest["assembly_strategy"], "edit_plan_generated_blocks")
        self.assertGreater(render_manifest["rendered_blocks"][0]["video_padding_sec"], 0.5)
        self.assertTrue(self.context.run_paths.final_lecture_path.exists())

    def test_missing_block_audio_uses_legacy_fallback_without_voice_request(self) -> None:
        self._write_manual_edit_plan(include_audio=False)
        result = run_stage(self.context, "assemble")
        self.assertEqual(result["audio_strategy"], "video_only")
        render_manifest = json.loads(self.context.run_paths.render_manifest_path.read_text(encoding="utf-8"))
        self.assertIn("Edit plan exists", " ".join(render_manifest["notes"]))

    def test_missing_block_audio_raises_when_voice_was_requested(self) -> None:
        self._write_manual_edit_plan(include_audio=False)
        context = build_context(ROOT, self.run_id, SourceInputs(generate_voice=True))
        with self.assertRaises(RuntimeError):
            assemble_stage._assemble(context)


if __name__ == "__main__":
    unittest.main()
