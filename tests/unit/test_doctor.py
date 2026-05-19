from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from screen_instructor.config import load_all_configs
from screen_instructor.doctor import run_doctor


class DoctorTests(unittest.TestCase):
    def test_run_doctor_returns_structured_checks(self) -> None:
        result = run_doctor(ROOT, load_all_configs(ROOT))
        self.assertIn(result["status"], {"pass", "partial", "fail"})
        self.assertEqual(result["repo_root"], str(ROOT))
        self.assertIsInstance(result["checks"], list)
        self.assertTrue(any(check["name"] == "python" for check in result["checks"]))
        self.assertTrue(any(check["name"] == "qwen3_voice" for check in result["checks"]))


if __name__ == "__main__":
    unittest.main()
