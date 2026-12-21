"""同梱した astra-101 と Codex の共通指示を配布する。"""
from pathlib import Path
import sys


MARKER = "Managed by GlobalAI: astra-101"
PACKAGE = Path("codex/astra-101")
CODEX = Path(".codex")


def package_files(root: Path, home: Path) -> dict[Path, Path]:
    package = root / PACKAGE
    sources = {home / ".agents/skills" / path.relative_to(package / "skills"): path
               for path in (package / "skills").rglob("*") if path.is_file()}
    sources.update({home / CODEX / "agents" / path.name: path for path in (package / "agents").glob("*.toml")})
    sources.update({home / CODEX / path.name: path for path in (package / "profiles").glob("*.config.toml")})
    return sources


def managed_files(home: Path) -> set[Path]:
    candidates = list((home / ".agents/skills").glob("astra-*/**/*"))
    candidates += list((home / CODEX / "agents").glob("*.toml")) + list((home / CODEX).glob("*.config.toml"))
    return {path for path in candidates if path.is_file() and MARKER in path.read_text(encoding="utf-8-sig", errors="ignore")}


def marked_source(path: Path, content: str) -> str:
    if path.suffix in {".toml", ".yaml"}:
        return f"# {MARKER}\n{content}"
    marker = f"<!-- {MARKER} -->\n"
    if path.name == "SKILL.md":
        end = content.index("\n---\n", 4) + len("\n---\n")
        return content[:end] + "\n" + marker + content[end:]
    return marker + content


def merge_block(text: str, name: str, body: str) -> str:
    begin, end = f"<!-- BEGIN {name} -->", f"<!-- END {name} -->"
    block = f"{begin}\n{body.strip()}\n{end}"
    if begin not in text and end not in text:
        return text.rstrip() + "\n\n" + block + "\n"
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError(f"AGENTS.md: invalid {name} block")
    return text[:text.index(begin)] + block + text[text.index(end) + len(end):]


def agents_text(root: Path, home: Path, claude_prefix: str) -> str:
    path = home / CODEX / "AGENTS.md"
    current = path.read_text(encoding="utf-8-sig") if path.exists() else "# Codex global instructions\n"
    policy = (root / "codex/AGENTS.md").read_text(encoding="utf-8-sig").strip()
    policy = policy.replace("{GlobalAI}", root.as_posix()).replace("{ClaudeConfig}", claude_prefix.rstrip("/"))
    # 以前に手で入れた同じ方針は、重複させず配布元の管理下に置く。
    if "<!-- BEGIN GlobalAI Codex -->" not in current and policy in current:
        current = current.replace(policy, f"<!-- BEGIN GlobalAI Codex -->\n{policy}\n<!-- END GlobalAI Codex -->", 1)
    current = merge_block(current, "GlobalAI Codex", policy)
    upstream = (root / PACKAGE / "AGENTS.md").read_text(encoding="utf-8-sig")
    return merge_block(current, "astra-101", upstream[upstream.index("## Working style"):])


def plan(root: Path, home: Path, claude_prefix: str, force: bool) -> tuple[dict[Path, str], set[Path]]:
    """変更対象と削除対象を、書き込む前に確かめる。既存の上流配布物はそのまま移行できる。"""
    sources = package_files(root, home)
    if not sources:
        raise ValueError(f"{root / PACKAGE}: astra-101 package is missing")
    contents: dict[Path, str] = {}
    for target, source in sources.items():
        raw = source.read_text(encoding="utf-8-sig")
        contents[target] = marked_source(source, raw)
        if target.exists():
            current = target.read_text(encoding="utf-8-sig")
            if current != raw and MARKER not in current and not force:
                raise ValueError(f"Refusing to overwrite hand-written astra-101 file: {target} (use --force to replace)")
    contents[home / CODEX / "AGENTS.md"] = agents_text(root, home, claude_prefix)
    if (home / CODEX / "AGENTS.override.md").exists():
        print("warning: AGENTS.override.md exists; Codex may not load the generated AGENTS.md", file=sys.stderr)
    return contents, managed_files(home) - contents.keys()


def backup_paths(root: Path, home: Path) -> list[Path]:
    """書き戻しのため、astra-101 が変更するファイルを列挙する。"""
    targets = set(package_files(root, home)) | managed_files(home) | {home / CODEX / "AGENTS.md"}
    return sorted(path.relative_to(home) for path in targets)
