"""Codex 用のスキルを書き戻すとき、外部のスキルを失わないことを確かめる。"""
import shutil
import tempfile
import unittest
from pathlib import Path

from claude_config_backup import BACKUP_DIR, CODEX_SKILLS, restore, save
from generated_file import GENERATED_MARKER


def write_skill(root: Path, name: str, text: str, generated: bool = False) -> Path:
    path = root / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{GENERATED_MARKER}\n{text}" if generated else text, encoding="utf-8")
    return path


class CodexBackupTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.claude = self.home / ".claude"
        self.claude.mkdir()
        self.skills = self.home / CODEX_SKILLS
        self.backup = self.claude / BACKUP_DIR / CODEX_SKILLS

    def test_restore_only_generated_skills(self) -> None:
        original = write_skill(self.skills, "global-skill", "before", True)
        extra = original.parent / "reference.md"
        extra.write_text("before", encoding="utf-8")
        removed = write_skill(self.skills, "removed-skill", "before", True)
        external = write_skill(self.skills, "astra-team", "before")
        save(self.claude, self.home, [], True)
        self.assertFalse((self.backup / "astra-team").exists())

        write_skill(self.skills, "global-skill", "after", True)
        extra.write_text("after", encoding="utf-8")
        shutil.rmtree(removed.parent)
        added = write_skill(self.skills, "new-global", "after", True)
        write_skill(self.skills, "astra-team", "updated")
        new_external = write_skill(self.skills, "astra-design-brief", "new")

        restore(self.claude, self.home, [], True)
        self.assertEqual(original.read_text(encoding="utf-8"), f"{GENERATED_MARKER}\nbefore")
        self.assertEqual(extra.read_text(encoding="utf-8"), "before")
        self.assertTrue(removed.is_file())
        self.assertFalse(added.parent.exists())
        self.assertEqual(external.read_text(encoding="utf-8"), "updated")
        self.assertEqual(new_external.read_text(encoding="utf-8"), "new")

    def test_legacy_backup_and_name_collision(self) -> None:
        write_skill(self.backup, "astra-team", "old external")
        write_skill(self.backup, "shared-name", "old generated", True)
        external = write_skill(self.skills, "astra-team", "new external")
        collision = write_skill(self.skills, "shared-name", "replacement external")

        restore(self.claude, self.home, [], True)
        self.assertEqual(external.read_text(encoding="utf-8"), "new external")
        self.assertEqual(collision.read_text(encoding="utf-8"), "replacement external")

    def test_paired_empty_backup_removes_only_new_generated_skills(self) -> None:
        save(self.claude, self.home, [], True)
        added = write_skill(self.skills, "global-skill", "generated", True)
        external = write_skill(self.skills, "astra-team", "new")

        restore(self.claude, self.home, [], True)
        self.assertFalse(added.parent.exists())
        self.assertTrue(external.is_file())

    def test_unpaired_backup_does_not_change_codex_after_pairing(self) -> None:
        save(self.claude, self.home, [], False)
        generated = write_skill(self.skills, "global-skill", "new", True)
        external = write_skill(self.skills, "astra-team", "new")

        restore(self.claude, self.home, [], True)
        self.assertTrue(generated.is_file())
        self.assertTrue(external.is_file())


if __name__ == "__main__":
    unittest.main()
