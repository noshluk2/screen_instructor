from __future__ import annotations

import unittest

from screen_instructor.ocr_engines import _extract_paddle_text


class PaddleTextExtractionTests(unittest.TestCase):
    def test_extracts_legacy_paddleocr_lines(self) -> None:
        raw = [[[[0, 0], [1, 0], [1, 1], [0, 1]], ("ros2 topic list", 0.92)]]

        lines, confidences = _extract_paddle_text(raw)

        self.assertEqual(lines, ["ros2 topic list"])
        self.assertEqual(confidences, [0.92])

    def test_extracts_paddleocr_v3_result_dict(self) -> None:
        raw = [{"rec_texts": ["LaserScan", "/scan"], "rec_scores": [0.88, 0.96]}]

        lines, confidences = _extract_paddle_text(raw)

        self.assertEqual(lines, ["LaserScan", "/scan"])
        self.assertEqual(confidences, [0.88, 0.96])


if __name__ == "__main__":
    unittest.main()
