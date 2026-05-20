from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from screen_instructor.cli import main


class PipelineIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run_id = "itest_pipeline_run"
        self.run_dir = ROOT / "workspace" / "runs" / self.run_id
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir)
        self.video_path = ROOT / "data" / "test_videos" / "itest_pipeline.mp4"
        self._create_test_video(self.video_path)

    def tearDown(self) -> None:
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir)
        if self.video_path.exists():
            self.video_path.unlink()
        source_workspace = ROOT / "data" / "inputs" / "workspaces" / "itest_ws"
        if source_workspace.exists():
            shutil.rmtree(source_workspace)
        terminal_log = ROOT / "data" / "inputs" / "terminal_logs" / "itest_terminal.log"
        if terminal_log.exists():
            terminal_log.unlink()

    def _run_cli(self, args: list[str]) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            exit_code = main(args)
        return exit_code, buffer.getvalue()

    def _create_test_video(self, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x360:d=1",
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=640x360:d=1",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    def _create_test_video_with_audio(self, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=640x360:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    def test_full_pipeline_run_creates_required_artifacts(self) -> None:
        exit_code, _ = self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "run",
                "--video",
                str(self.video_path),
                "--run-id",
                self.run_id,
            ]
        )
        self.assertEqual(exit_code, 0)
        expected_paths = [
            self.run_dir / "manifest.json",
            self.run_dir / "media" / "media_manifest.json",
            self.run_dir / "audio" / "source_audio_manifest.json",
            self.run_dir / "cache" / "stage_cache.json",
            self.run_dir / "segments.json",
            self.run_dir / "frame_manifest.jsonl",
            self.run_dir / "regions.jsonl",
            self.run_dir / "ocr_blocks.jsonl",
            self.run_dir / "reports" / "ocr_quality.json",
            self.run_dir / "frame_labels.jsonl",
            self.run_dir / "changes.jsonl",
            self.run_dir / "events.jsonl",
            self.run_dir / "context_graph.json",
            self.run_dir / "chapter_summary.md",
            self.run_dir / "objective_timeline.md",
            self.run_dir / "conceptual_timeline.md",
            self.run_dir / "final_teaching_transcript.md",
            self.run_dir / "timeline" / "lecture_timeline.jsonl",
            self.run_dir / "timeline" / "concept_requests.jsonl",
            self.run_dir / "timeline" / "lecture_plan.json",
            self.run_dir / "timeline" / "lecture_edit_plan.json",
            self.run_dir / "timeline" / "lecture_segments.json",
            self.run_dir / "timeline" / "teaching_notes.jsonl",
            self.run_dir / "script" / "script_chunks.jsonl",
            self.run_dir / "script" / "lecture_script.md",
            self.run_dir / "script" / "lecture_ready_transcript.md",
            self.run_dir / "script" / "subtitles.srt",
            self.run_dir / "components" / "component_manifest.json",
            self.run_dir / "components" / "component_summary.json",
            self.run_dir / "components" / "component_trace.jsonl",
            self.run_dir / "audio" / "narration_manifest.json",
            self.run_dir / "reports" / "timing_qa.json",
            self.run_dir / "render" / "render_manifest.json",
            self.run_dir / "render" / "final_lecture.mp4",
            self.run_dir / "quality_report.json",
        ]
        for path in expected_paths:
            self.assertTrue(path.exists(), str(path))
        render_manifest = json.loads((self.run_dir / "render" / "render_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(render_manifest["audio_strategy"], "video_only")
        self.assertTrue(render_manifest["final_lecture_exists"])

    def test_lecture_command_reports_progress_and_ready_video(self) -> None:
        exit_code, output = self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "lecture",
                str(self.video_path),
                "--run-id",
                self.run_id,
            ]
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("[01/", output)
        self.assertIn("Executing ingest", output)
        self.assertIn("Completed assemble", output)
        self.assertIn("Your video is ready:", output)
        self.assertIn("render/final_lecture.mp4", output)
        self.assertIn("Stage logs:", output)
        self.assertIn("Component summary:", output)

    def test_rerun_reuses_stage_cache_for_unchanged_video(self) -> None:
        args = [
            "--repo-root",
            str(ROOT),
            "run",
            "--video",
            str(self.video_path),
            "--run-id",
            self.run_id,
        ]
        exit_code, _ = self._run_cli(args)
        self.assertEqual(exit_code, 0)
        exit_code, _ = self._run_cli(args)
        self.assertEqual(exit_code, 0)
        stage_summary = json.loads((self.run_dir / "reports" / "stage_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(stage_summary["stages"]["segment"]["status"], "cached")
        self.assertEqual(stage_summary["stages"]["sample"]["status"], "cached")

    def test_assemble_preserves_source_audio_when_generated_audio_is_missing(self) -> None:
        self._create_test_video_with_audio(self.video_path)
        exit_code, _ = self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "run",
                "--video",
                str(self.video_path),
                "--run-id",
                self.run_id,
            ]
        )
        self.assertEqual(exit_code, 0)
        render_manifest = json.loads((self.run_dir / "render" / "render_manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(render_manifest["source_video_has_audio"])
        self.assertEqual(render_manifest["audio_strategy"], "source_video_audio")
        self.assertTrue((self.run_dir / "render" / "final_lecture.mp4").exists())

    def test_default_run_is_video_only(self) -> None:
        exit_code, _ = self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "run",
                "--video",
                str(self.video_path),
                "--run-id",
                self.run_id,
            ]
        )
        self.assertEqual(exit_code, 0)
        self.assertFalse((self.run_dir / "sources" / "source_bundle.json").exists())
        lecture_script = (self.run_dir / "script" / "lecture_script.md").read_text(encoding="utf-8")
        self.assertIn("Lecture Script", lecture_script)

    def test_review_command_generates_html(self) -> None:
        self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "run",
                "--video",
                str(self.video_path),
                "--run-id",
                self.run_id,
            ]
        )
        exit_code, _ = self._run_cli(
            [
                "--repo-root",
                str(ROOT),
                "review",
                "--run-id",
                self.run_id,
            ]
        )
        self.assertEqual(exit_code, 0)
        self.assertTrue((self.run_dir / "reports" / "review.html").exists())


if __name__ == "__main__":
    unittest.main()
