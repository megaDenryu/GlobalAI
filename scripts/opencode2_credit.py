"""opencode2 に登録した Anthropic の API の残高を、台帳から概算する。

Anthropic に、残高を読む公式の API は無い。そこで、web の画面で見た残高を基準にして台帳へ書き(set)、
その後に opencode2 が使った費用(opencode2 stats の推定値)を引いて、残高を概算する(status)。
費用は、opencode が、トークン数と単価から計算した推定値で、請求額そのものではない。opencode2 を通さない使い方は、数えられない。

    python opencode2_credit.py set --bucket "A=199.99@2026-12-01T09:00+09:00" --bucket "B=200"
    python opencode2_credit.py status [--json]

--bucket は 名前=残高[@期限] である。期限は時差付きの ISO 形式で書く。口が複数あるときは、期限の早い口から減るものとして概算する。
台帳は ~/.local/share/opencode/credit-ledger.json に置く(アカウントの金額なので、リポジトリには置かない)。
受け止められずに落ちた例外は、例外の跡を遡る材料(`hooks/ハーネスの記録の集め/遡る材料.py`)に書く。引数は残高を含むので書かない。
"""
import argparse
import io
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

LEDGER = Path.home() / ".local/share/opencode/credit-ledger.json"
PROVIDER = "anthropic"


def lifetime_cost() -> float:
    """opencode2 が Anthropic へ使った費用の通算(ドル)"""
    exe = shutil.which("opencode2") or shutil.which("opencode")
    if exe is None:
        raise SystemExit("opencode2 も opencode も PATH に見つからない。費用の通算を読めない。")
    command = [exe, "stats", "--all", "--models", "--limit", "1000", "--json"]
    out = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return sum(m["cost"] for m in json.loads(out)["models"] if m["model"]["providerID"] == PROVIDER)


def parse_bucket(text: str) -> dict:
    name, _, rest = text.partition("=")
    amount, _, expires = rest.partition("@")
    if expires:
        datetime.fromisoformat(expires)  # 書式のエラーをここで知らせる
    return {"name": name, "amount": float(amount), "expires": expires or None}


def set_ledger(buckets: list[str]) -> None:
    ledger = {"baseline_cost": lifetime_cost(), "set_at": datetime.now().astimezone().isoformat(), "buckets": [parse_bucket(b) for b in buckets]}
    LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"台帳を書いた: {LEDGER}")


def status() -> dict:
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    now = datetime.now().astimezone()
    used = lifetime_cost() - ledger["baseline_cost"]
    rows, total, expired = [], 0.0, []
    for bucket in sorted(ledger["buckets"], key=lambda b: b["expires"] or "9999"):
        spent = min(used, bucket["amount"])
        used -= spent
        left = bucket["amount"] - spent
        end = datetime.fromisoformat(bucket["expires"]).astimezone() if bucket["expires"] else None
        hours = round((end - now).total_seconds() / 3600, 1) if end else None
        if end and end <= now:
            expired.append(bucket["name"])
        else:
            total += left
        rows.append({"name": bucket["name"], "left": round(left, 4), "expires": bucket["expires"], "hours_left": hours})
    return {"since": ledger["set_at"], "spent_since": round(lifetime_cost() - ledger["baseline_cost"], 4), "remaining_usable": round(total, 4), "buckets": rows, "expired": expired}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("set").add_argument("--bucket", action="append", required=True)
    sub.add_parser("status").add_argument("--json", action="store_true")
    args = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows の既定の文字コードでは日本語が化ける
    if args.command == "set":
        return set_ledger(args.bucket)
    result = status()
    if args.json:
        return print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"基準({result['since']})から使った費用(推定): ${result['spent_since']}\n使える残高(概算): ${result['remaining_usable']}")
    for row in result["buckets"]:
        print(f"  {row['name']}: 残り ${row['left']} / 期限 {row['expires'] or '未設定'} / 期限まで {row['hours_left'] if row['hours_left'] is not None else '-'} 時間")
    if result["expired"]:
        print(f"注意: 期限が切れた口がある({', '.join(result['expired'])})。web の残高で set し直す")


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("opencode2_credit").落ちたら書く(引数を書く=False)
    main()
