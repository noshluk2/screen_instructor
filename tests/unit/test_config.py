from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from screen_instructor.config import load_all_configs


class ConfigLoadingTests(unittest.TestCase):
    def test_load_all_configs(self) -> None:
        config = load_all_configs(ROOT)
        self.assertIn("project", config)
        self.assertIn("pipeline", config)
        self.assertIn("segmentation", config)
        self.assertIn("sampling", config)
        self.assertIn("ocr", config)
        self.assertIn("models", config)
        self.assertIn("voice", config)
        self.assertIn("sources", config)
        self.assertIn("ros", config)
        self.assertIn("testing", config)


if __name__ == "__main__":
    unittest.main()
