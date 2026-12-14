import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import lint_skill_edit as hook


class SkillEditHookTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def file(self, relative: str, text: str = "") -> Path:
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def event(self, path: str, *, tool: str = "write_file") -> dict:
        return {"toolCall": {"name": tool, "args": {"Path": path}}, "cwd": str(self.root), "result": "Original result"}

    def test_clean_edit_preserves_output(self):
        target = self.file("skills/sample/SKILL.md")
        with patch.object(hook, "lint_skill", return_value=[]) as skill, patch.object(hook, "lint_markdown", return_value=[]):
            self.assertEqual(hook.response(self.event(str(target)), self.root), {})
            skill.assert_called_once_with(target, self.root)

    def test_added_diagnostics_preserve_original_and_handle_relative_private_skill(self):
        target = self.file(".agents/skills/sample/SKILL.md")
        event = self.event("sample/SKILL.md", tool="edit_file")
        event["cwd"] = str(target.parent.parent)
        with patch.object(hook, "lint_skill", return_value=["A finding."]) as skill, patch.object(hook, "lint_markdown", return_value=[]):
            actual = hook.response(event, self.root)
            skill.assert_called_once_with(target, self.root)
        self.assertEqual(actual, {"overwriteResult": "Original result\n\nSkill authoring checks:\nA finding."})

    def test_skips_unrelated_failed_and_older_events(self):
        self.file("README.md")
        self.file("skills/sample/SKILL.md")
        failed = {**self.event("skills/sample/SKILL.md"), "error": "Write failed"}
        older = self.event("skills/sample/SKILL.md")
        older.pop("result")
        with patch.object(hook, "lint_skill") as skill, patch.object(hook, "lint_markdown") as markdown:
            for event in (self.event("README.md"), failed, older):
                self.assertEqual(hook.response(event, self.root), {})
            skill.assert_not_called()
            markdown.assert_not_called()

    def test_skips_symlink_and_path_traversal_outside_the_skill_tree(self):
        target = self.file("private/SKILL.md")
        link = self.root / "skills/sample/SKILL.md"
        link.parent.mkdir(parents=True)
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("The filesystem does not support symlinks")
        self.assertEqual(hook.response(self.event(str(link)), self.root), {})
        self.assertEqual(hook.response(self.event("skills/sample/../../private/SKILL.md"), self.root), {})
        local = self.file("skills/router/SKILL.md")
        outside_child = target.parent / "child"
        outside_child.mkdir()
        bridge = local.parent / "bridge"
        bridge.symlink_to(outside_child, target_is_directory=True)
        alias = bridge / ".." / "SKILL.md"
        self.assertEqual(alias.resolve(), target)
        self.assertIsNone(hook.edited_skill_file(self.event(str(alias)), self.root))

    def test_optional_linter_missing_keeps_required_check_and_surfaces_setup(self):
        target = self.file("skills/sample/SKILL.md")
        output = json.dumps({"findings": [{"id": "SK007", "file": "SKILL.md", "line": 3, "message": "Too long."}]})
        with patch.object(hook.shutil, "which", return_value=None), patch.object(
            hook, "run_check", return_value=subprocess.CompletedProcess([], 1, output, "")
        ) as run:
            message = hook.response(self.event(str(target)), self.root)["overwriteResult"]
        self.assertIn("SK007 skills/sample/SKILL.md:3", message)
        self.assertIn("uv tool install lintlang==0.10.0", message)
        self.assertIn("uv tool install rumdl", message)
        run.assert_called_once()

    def test_python_syntax_check_writes_no_bytecode(self):
        target = self.file("skills/sample/scripts/demo.py", "def broken(:\n")
        response = hook.response(self.event(str(target)), self.root)
        self.assertIn("skills/sample/scripts/demo.py:1", response["overwriteResult"])
        target.write_text("answer = 42\n", encoding="utf-8")
        self.assertEqual(hook.response(self.event(str(target)), self.root), {})
        self.assertFalse((target.parent / "__pycache__").exists())


if __name__ == "__main__":
    unittest.main()
