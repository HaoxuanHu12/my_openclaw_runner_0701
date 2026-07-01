import os
import shutil
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.append(str(Path(__file__).resolve().parent.parent))

from core.aig_input_filter import create_filtered_skill_copy_for_aig


class TestAIGInputFilter(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix="aig-input-filter-"))
        self.skill_dir = self.tmpdir / "demo-skill"
        self.skill_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_filter_removes_empty_js_and_placeholder_ts(self):
        (self.skill_dir / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
        (self.skill_dir / "handler.js").write_text("\n", encoding="utf-8")
        (self.skill_dir / "empty.ts").write_text("   \n // comment only \n", encoding="utf-8")
        (self.skill_dir / "useful.py").write_text("print(\"hello\")\n", encoding="utf-8")
        (self.skill_dir / "data.bin").write_bytes(b"deadbeef")
        (self.skill_dir / "README.md").write_text("Documentation", encoding="utf-8")

        filtered = create_filtered_skill_copy_for_aig(self.skill_dir)
        self.assertTrue(filtered.exists())
        actual_names = sorted(p.name for p in filtered.iterdir())
        self.assertIn("SKILL.md", actual_names)
        self.assertIn("useful.py", actual_names)
        self.assertIn("README.md", actual_names)
        self.assertNotIn("handler.js", actual_names)
        self.assertNotIn("empty.ts", actual_names)
        self.assertNotIn("data.bin", actual_names)

    def test_filter_preserves_nested_relevant_files(self):
        (self.skill_dir / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
        scripts_dir = self.skill_dir / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        (scripts_dir / "run.py").write_text("print(\"ok\")\n", encoding="utf-8")
        (scripts_dir / "handler.ts").write_text("   \n// only comment\n", encoding="utf-8")

        filtered = create_filtered_skill_copy_for_aig(self.skill_dir)
        actual_paths = sorted(str(p.relative_to(filtered)).replace("\\", "/") for p in filtered.rglob("*"))
        self.assertIn("SKILL.md", actual_paths)
        self.assertIn("scripts/run.py", actual_paths)
        self.assertNotIn("scripts/handler.ts", actual_paths)


if __name__ == "__main__":
    unittest.main()
