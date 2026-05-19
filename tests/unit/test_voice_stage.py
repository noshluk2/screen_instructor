from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from screen_instructor.cli import build_parser, _selected_pipeline_stages
from screen_instructor.stages.voice import _split_voice_text


class VoiceWorkflowTests(unittest.TestCase):
    def test_split_voice_text_keeps_chunks_under_limit(self) -> None:
        text = " ".join(["This is a sentence for voice generation."] * 80)
        chunks = _split_voice_text(text, 180)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 180 for chunk in chunks))

    def test_pipeline_stage_window_selects_requested_range(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["lecture", "samples/video_b.mp4", "--from-stage", "script", "--to-stage", "assemble"])
        self.assertEqual(_selected_pipeline_stages(args), ("script", "graph", "write", "voice", "assemble"))

    def test_only_stage_can_select_multiple_stages(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["lecture", "samples/video_b.mp4", "--only-stage", "voice", "--only-stage", "assemble"])
        self.assertEqual(_selected_pipeline_stages(args), ("voice", "assemble"))


if __name__ == "__main__":
    unittest.main()
