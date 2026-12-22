"""同梱した astra-101 と Codex の共通指示を配布し、無効にしたら取り除く。

仕様:
- 目的: astra-101 の導入と取りやめを、PC ごとの設定1つ(`~/.agents/globalai-codex.toml` の `astra-101`)で切り替えられるようにする。
- 有効のとき: 管理の印(MARKER)を付けて配布する。印の無い手書きの同名ファイルは残し、そのファイルだけを配らずに警告する(`--force` で上書きする)。
- 無効のとき: 印のあるファイルと、AGENTS.md の印で囲んだ部分だけを取り除く。
- 物差し: 切り替えた後に、設定と食い違う配布物が残らないこと。手書きのファイルを失わないこと。
- 見つける者: 生成器の `--check`(OUTDATED・STALE)と、毎回の警告。更新器が警告を利用者へ流す。
"""
from pathlib import Path
import sys


MARKER = "Managed by GlobalAI: astra-101"
PACKAGE = Path("codex/astra-101")
CODEX = Path(".codex")
BLOCKS = ("GlobalAI Codex", "astra-101")
AGENTS_HEADING = "# Codex global instructions\n"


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


def conflicting_files(root: Path, home: Path) -> set[Path]:
    """配布先にある、管理の印が無く上流とも異なる手書きのファイル。"""
    conflicts = set()
    for target, source in package_files(root, home).items():
        if target.exists():
            current = target.read_text(encoding="utf-8-sig")
            if MARKER not in current and current != source.read_text(encoding="utf-8-sig"):
                conflicts.add(target)
    return conflicts


def split_block(text: str, name: str) -> tuple[str, str] | None:
    """印で囲んだ部分の前と後ろ。印が無ければ None。"""
    begin, end = f"<!-- BEGIN {name} -->", f"<!-- END {name} -->"
    if begin not in text and end not in text:
        return None
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError(f"AGENTS.md: invalid {name} block")
    return text[:text.index(begin)], text[text.index(end) + len(end):]


def merge_block(text: str, name: str, body: str) -> str:
    block = f"<!-- BEGIN {name} -->\n{body.strip()}\n<!-- END {name} -->"
    around = split_block(text, name)
    if around is None:
        return text.rstrip() + "\n\n" + block + "\n"
    return around[0] + block + around[1]


def remove_block(text: str, name: str) -> str:
    around = split_block(text, name)
    if around is None:
        return text
    kept = [part.strip("\n") for part in around if part.strip()]
    return "\n\n".join(kept) + "\n" if kept else ""


def agents_text(root: Path, home: Path, claude_prefix: str) -> str:
    path = home / CODEX / "AGENTS.md"
    current = path.read_text(encoding="utf-8-sig") if path.exists() else AGENTS_HEADING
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
    kept = set() if force else conflicting_files(root, home)
    for target in sorted(kept):
        print(f"warning: kept hand-written file, so astra-101 does not provide it: {target} (use --force to replace)", file=sys.stderr)
    contents = {target: marked_source(source, source.read_text(encoding="utf-8-sig")) for target, source in sources.items() if target not in kept}
    contents[home / CODEX / "AGENTS.md"] = agents_text(root, home, claude_prefix)
    if (home / CODEX / "AGENTS.override.md").exists():
        print("warning: AGENTS.override.md exists; Codex may not load the generated AGENTS.md", file=sys.stderr)
    return contents, managed_files(home) - contents.keys()


def withdrawal(home: Path) -> tuple[dict[Path, str], set[Path]]:
    """無効のときの、変更対象と削除対象。手書きのファイルと、AGENTS.md の印の外は残す。"""
    path = home / CODEX / "AGENTS.md"
    current = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    remaining = current
    for name in BLOCKS:
        remaining = remove_block(remaining, name)
    if remaining == current:
        return {}, managed_files(home)
    if remaining in ("", AGENTS_HEADING):
        return {}, managed_files(home) | {path}
    return {path: remaining}, managed_files(home)


def backup_paths(root: Path, home: Path, enabled: bool) -> list[Path]:
    """書き戻しのため、astra-101 が変更するファイルを列挙する。触らない手書きのファイルは、古い写しで上書きしないよう含めない。"""
    if enabled:
        targets = set(package_files(root, home)) - conflicting_files(root, home) | managed_files(home) | {home / CODEX / "AGENTS.md"}
    else:
        contents, removed = withdrawal(home)
        targets = contents.keys() | removed
    return sorted(path.relative_to(home) for path in targets)
