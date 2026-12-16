"""Contract test for bundled subagent `agents/harness-auditor.md`."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / "agents" / "harness-auditor.md"


class TestHarnessAuditorContract(unittest.TestCase):
    def test_harness_auditor_spec(self) -> None:
        self.assertTrue(AGENT.is_file())
        text = AGENT.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 50)
        self.assertRegex(text, r"(?m)^name:\s*harness-auditor\s*$")
        self.assertRegex(text, r"(?m)^model:\s*\S+")
        self.assertRegex(text, r"(?m)^tools:\s*.+")
        self.assertRegex(text, r"(?i)(입출력|출력|schema|contract)")
        self.assertRegex(text, r"(?i)(금지|timeout|max_steps)")
        self.assertRegex(text, r"(?i)(검증|verify|unittest)")


if __name__ == "__main__":
    unittest.main()
