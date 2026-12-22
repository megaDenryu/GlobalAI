"""同梱した astra-101 と Codex の共通指示を配布し、無効にしたら取り除く。

仕様:
- 目的: astra-101 の導入と取りやめを、PC ごとの設定1つ(`~/.agents/globalai-codex.toml` の `astra-101`)で切り替えられるようにする。
- 有効のとき: 配布先のパスを入れた管理の印を付けて配布する。複製して作った手書きのファイルは、印のパスが自分のパスと違うので、配布物と見なさない。印の無い手書きの同名ファイルは残し、そのファイルだけを配らずに警告する(`--force` で上書きする)。
- 無効のとき: 印のあるファイルと、AGENTS.md の囲みのうち印のあるものだけを取り除く。前から手書きされていた参照方針を取り込んだ囲みは、囲みだけを外して文を残す。上流の手順で入れたもの(印が無い)には触らない。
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
BLOCK_MARK = f"<!-- {MARKER} -->"
ADOPTED_MARK = f"<!-- {MARKER} (adopted) -->"  # 前から手書きされていた文を取り込んだ囲み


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
    return {path for path in candidates if path.is_file() and file_marker(home, path) in path.read_text(encoding="utf-8-sig", errors="ignore")}


def file_marker(home: Path, target: Path) -> str:
    return f"{MARKER} ({target.relative_to(home).as_posix()})"


def marked_source(home: Path, target: Path, content: str) -> str:
    if target.suffix in {".toml", ".yaml"}:
        return f"# {file_marker(home, target)}\n{content}"
    marker = f"<!-- {file_marker(home, target)} -->\n"
    if target.name == "SKILL.md":
        end = content.index("\n---\n", 4) + len("\n---\n")
        return content[:end] + "\n" + marker + content[end:]
    return marker + content


def conflicting_files(root: Path, home: Path) -> set[Path]:
    """配布先にある、管理の印が無く上流とも異なる手書きのファイル。"""
    conflicts = set()
    for target, source in package_files(root, home).items():
        if target.exists():
            current = target.read_text(encoding="utf-8-sig", errors="replace")
            if file_marker(home, target) not in current and current != source.read_text(encoding="utf-8-sig"):
                conflicts.add(target)
    return conflicts


def split_block(text: str, name: str) -> tuple[str, str, str] | None:
    """囲みの前・中・後ろ。囲みが無ければ None。"""
    begin, end = f"<!-- BEGIN {name} -->", f"<!-- END {name} -->"
    if begin not in text and end not in text:
        return None
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError(f"AGENTS.md: invalid {name} block")
    return text[:text.index(begin)], text[text.index(begin) + len(begin):text.index(end)], text[text.index(end) + len(end):]


def merge_block(text: str, name: str, mark: str, body: str) -> str:
    block = f"<!-- BEGIN {name} -->\n{mark}\n{body.strip()}\n<!-- END {name} -->"
    parts = split_block(text, name)
    if parts is None:
        return text.rstrip() + "\n\n" + block + "\n"
    return parts[0] + block + parts[2]


def remove_block(text: str, name: str) -> str:
    parts = split_block(text, name)
    if parts is None or (BLOCK_MARK not in parts[1] and ADOPTED_MARK not in parts[1]):
        return text
    adopted = parts[1].replace(ADOPTED_MARK, "") if ADOPTED_MARK in parts[1] else ""
    kept = [part.strip("\n") for part in (parts[0], adopted, parts[2]) if part.strip()]
    return "\n\n".join(kept) + "\n" if kept else ""


def read_agents(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: not UTF-8 ({error})") from error


def agents_text(root: Path, home: Path, claude_prefix: str) -> str:
    path = home / CODEX / "AGENTS.md"
    current = read_agents(path) if path.exists() else AGENTS_HEADING
    policy = (root / "codex/AGENTS.md").read_text(encoding="utf-8-sig").strip()
    policy = policy.replace("{GlobalAI}", root.as_posix()).replace("{ClaudeConfig}", claude_prefix.rstrip("/"))
    # 以前に手で入れた同じ方針は、重複させず配布元の管理下に置く。
    if "<!-- BEGIN GlobalAI Codex -->" not in current and policy in current:
        current = current.replace(policy, f"<!-- BEGIN GlobalAI Codex -->\n{policy}\n<!-- END GlobalAI Codex -->", 1)
    existing = split_block(current, "GlobalAI Codex")
    mark = BLOCK_MARK if existing is None or BLOCK_MARK in existing[1] else ADOPTED_MARK
    current = merge_block(current, "GlobalAI Codex", mark, policy)
    upstream = (root / PACKAGE / "AGENTS.md").read_text(encoding="utf-8-sig")
    return merge_block(current, "astra-101", BLOCK_MARK, upstream[upstream.index("## Working style"):])


def plan(root: Path, home: Path, claude_prefix: str, force: bool) -> tuple[dict[Path, str], set[Path]]:
    """変更対象と削除対象を、書き込む前に確かめる。既存の上流配布物はそのまま移行できる。"""
    sources = package_files(root, home)
    if not sources:
        raise ValueError(f"{root / PACKAGE}: astra-101 package is missing")
    kept = set() if force else conflicting_files(root, home)
    for target in sorted(kept):
        print(f"warning: kept hand-written file, so astra-101 does not provide it: {target} (use --force to replace)", file=sys.stderr)
    contents = {target: marked_source(home, target, source.read_text(encoding="utf-8-sig")) for target, source in sources.items() if target not in kept}
    contents[home / CODEX / "AGENTS.md"] = agents_text(root, home, claude_prefix)
    if (home / CODEX / "AGENTS.override.md").exists():
        print("warning: AGENTS.override.md exists; Codex may not load the generated AGENTS.md", file=sys.stderr)
    return contents, managed_files(home) - contents.keys()


def withdrawal(home: Path) -> tuple[dict[Path, str], set[Path]]:
    """無効のときの、変更対象と削除対象。管理の印の無いものは残す。"""
    path = home / CODEX / "AGENTS.md"
    current = read_agents(path) if path.exists() else ""
    if MARKER not in current:
        return {}, managed_files(home)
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
