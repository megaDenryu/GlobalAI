"""astra-101 の配布・移行・設定の書き戻しを確認する。"""
import tempfile
import unittest
from pathlib import Path

import astra101
import claude_config_backup
from codex_pairing import CodexPairing


ROOT = Path(__file__).resolve().parents[1]


class Astra101Test(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.claude = self.home / ".claude"
        self.claude.mkdir()

    def write(self, target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")

    def test_pairing_is_opt_in(self) -> None:
        path = self.home / ".agents/globalai-codex.toml"
        self.assertFalse(CodexPairing.read(self.home).astra101)
        self.write(path, 'claude-dir = "~/.claude"\n')
        self.assertFalse(CodexPairing.read(self.home).astra101)
        self.write(path, 'claude-dir = "~/.claude"\nastra-101 = true\n')
        pairing = CodexPairing.read(self.home)
        self.assertTrue(pairing.astra101)
        self.assertTrue(pairing.is_paired(self.claude))
        self.assertFalse(pairing.is_paired(self.home / ".claude-work"))

    def test_migrate_upstream_and_preserve_custom_instructions(self) -> None:
        sources = astra101.package_files(ROOT, self.home)
        for target, source in sources.items():
            self.write(target, source.read_text(encoding="utf-8"))
        agents = self.home / ".codex/AGENTS.md"
        self.write(agents, "# My instructions\n\nKeep this.\n\n<!-- BEGIN astra-101 -->\nOld\n<!-- END astra-101 -->\n")
        contents, stale = astra101.plan(ROOT, self.home, "~/.claude/", False)
        self.assertEqual(len(sources), 39)
        self.assertEqual(stale, set())
        self.assertIn("Keep this.", contents[agents])
        for path, text in contents.items():
            self.write(path, text)
        self.assertEqual(astra101.plan(ROOT, self.home, "~/.claude/", False), (contents, set()))
        self.assertEqual(contents[agents].count("<!-- BEGIN astra-101 -->"), 1)

    def test_conflict_and_stale_files(self) -> None:
        target = self.home / ".codex/agents/builder.toml"
        self.write(target, 'name = "custom"\n')
        changes, _ = astra101.plan(ROOT, self.home, "~/.claude/", False)
        self.assertNotIn(target, changes)
        self.assertIn(self.home / ".codex/agents/judge.toml", changes)
        stale_path = self.home / ".codex/obsolete.config.toml"
        self.write(stale_path, f"# {astra101.file_marker(self.home, stale_path)}\n")
        external = self.home / ".codex/other.config.toml"
        self.write(external, 'model = "other"\n')
        changes, stale = astra101.plan(ROOT, self.home, "~/.claude/", True)
        self.assertIn(target, changes)
        self.assertEqual(stale, {stale_path})
        self.assertNotIn(external, changes)

    def test_existing_globalai_policy_is_adopted_once(self) -> None:
        agents = self.home / ".codex/AGENTS.md"
        policy = (ROOT / "codex/AGENTS.md").read_text(encoding="utf-8").strip()
        policy = policy.replace("{GlobalAI}", ROOT.as_posix()).replace("{ClaudeConfig}", "~/.claude")
        self.write(agents, f"# Codex global instructions\n\n{policy}\n")
        contents, _ = astra101.plan(ROOT, self.home, "~/.claude/", False)
        self.assertEqual(contents[agents].count("## GlobalAI の参照方針"), 1)
        self.assertIn("<!-- BEGIN GlobalAI Codex -->", contents[agents])

    def test_backup_restores_only_astra_config_paths(self) -> None:
        agents = self.home / ".codex/AGENTS.md"
        external = self.home / ".codex/agents/custom.toml"
        self.write(agents, "My existing instructions\n")
        self.write(external, 'name = "custom"\n')
        paths = astra101.backup_paths(ROOT, self.home, True)
        claude_config_backup.save(self.claude, self.home, [], True, paths)
        changes, _ = astra101.plan(ROOT, self.home, "~/.claude/", False)
        for path, text in changes.items():
            self.write(path, text)
        self.write(external, 'name = "updated"\n')
        claude_config_backup.restore(self.claude, self.home, [], True)
        self.assertEqual(agents.read_text(encoding="utf-8"), "My existing instructions\n")
        self.assertFalse((self.home / ".codex/astra.config.toml").exists())
        self.assertFalse((self.home / ".agents/skills/astra-team").exists())
        self.assertEqual(external.read_text(encoding="utf-8"), 'name = "updated"\n')

    def test_tracked_config_snapshot_keeps_unrelated_skills(self) -> None:
        backup = self.claude / "temporary-backup"
        backup.mkdir()
        external = self.home / ".agents/skills/custom/SKILL.md"
        self.write(external, "before")
        paths = astra101.backup_paths(ROOT, self.home, True)
        claude_config_backup.save_astra(self.home, backup, paths)
        changes, _ = astra101.plan(ROOT, self.home, "~/.claude/", False)
        for path, text in changes.items():
            self.write(path, text)
        self.write(external, "after")
        claude_config_backup.restore_astra(self.home, backup)
        self.assertFalse((self.home / ".codex/AGENTS.md").exists())
        self.assertFalse((self.home / ".agents/skills/astra-team/SKILL.md").exists())
        self.assertEqual(external.read_text(encoding="utf-8"), "after")


if __name__ == "__main__":
    unittest.main()
