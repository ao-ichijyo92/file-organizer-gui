"""ファイル自動仕分け・リネームツール（コア部分）。

フォルダ直下のファイルを、ルールに従って種類別フォルダへ仕分け・リネームします。

安全設計
  - 既定はプレビュー（dry-run）。実行するまでファイルには一切触れません。
  - ファイルの「移動」と「リネーム」のみ。削除・上書きは行いません（同名は連番を付けて回避）。
  - 実行ごとに移動ログ（CSV）を残し、あとから元の場所へ復元できます。
"""
from __future__ import annotations

import csv
import hashlib
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

LOG_DIR_NAME = "_整理ログ"
DUP_DIR_NAME = "重複"
DEFAULT_PATTERN = "{date}_{name}{ext}"
INVALID_CHARS = re.compile(r'[\\/:*?"<>|]')

# 拡張子 → フォルダ名
DEFAULT_EXT_RULES: dict[str, list[str]] = {
    "画像": ["jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "svg"],
    "PDF": ["pdf"],
    "Excel": ["xlsx", "xls", "xlsm", "csv"],
    "Word": ["docx", "doc"],
    "PowerPoint": ["pptx", "ppt"],
    "テキスト": ["txt", "md", "log"],
    "圧縮ファイル": ["zip", "7z", "rar", "tar", "gz"],
    "動画": ["mp4", "mov", "avi", "mkv"],
    "音声": ["mp3", "wav", "m4a"],
}
# ファイル名に含まれるキーワード → フォルダ名（拡張子より優先）
DEFAULT_KEYWORD_RULES: dict[str, list[str]] = {
    "請求書": ["請求書", "invoice"],
    "見積書": ["見積", "estimate", "quotation"],
    "契約書": ["契約", "contract"],
    "領収書": ["領収", "receipt"],
    "議事録": ["議事録", "minutes"],
}
OTHER_DIR = "その他"


@dataclass
class Rules:
    ext_rules: dict[str, list[str]]
    keyword_rules: dict[str, list[str]]

    @classmethod
    def default(cls) -> "Rules":
        return cls({k: list(v) for k, v in DEFAULT_EXT_RULES.items()},
                   {k: list(v) for k, v in DEFAULT_KEYWORD_RULES.items()})

    @classmethod
    def from_json(cls, path: Path) -> "Rules":
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("ext_rules", DEFAULT_EXT_RULES), data.get("keyword_rules", DEFAULT_KEYWORD_RULES))


@dataclass
class Move:
    src: Path
    dst: Path
    category: str
    reason: str  # 例: 「キーワード『請求書』」「拡張子 .pdf」「重複（同一内容）」


# ---------------------------------------------------------------- 判定
def categorize(name: str, rules: Rules) -> tuple[str, str]:
    lower = name.lower()
    for folder, words in rules.keyword_rules.items():
        for w in words:
            if w.lower() in lower:
                return folder, f"キーワード『{w}』"
    ext = Path(name).suffix.lower().lstrip(".")
    for folder, exts in rules.ext_rules.items():
        if ext in exts:
            return folder, f"拡張子 .{ext}"
    return OTHER_DIR, "該当ルールなし"


def sanitize(name: str) -> str:
    return INVALID_CHARS.sub("_", name).strip().rstrip(".")


def unique_path(path: Path, taken: set[Path]) -> Path:
    """既存ファイル・計画済みの移動先と重ならないパスを返す（重なる場合は _2, _3 ... を付与）。"""
    if path not in taken and not path.exists():
        return path
    n = 2
    while True:
        cand = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if cand not in taken and not cand.exists():
            return cand
        n += 1


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def list_targets(folder: Path) -> list[Path]:
    """仕分け対象（フォルダ直下の通常ファイル。隠しファイル・一時ファイルは除外）。"""
    out = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.name.startswith((".", "~$")) or p.name.lower() in ("thumbs.db", "desktop.ini"):
            continue
        out.append(p)
    return out


# ---------------------------------------------------------------- 計画（プレビュー）
def build_plan(folder: Path, rules: Rules | None = None, rename: bool = True,
               pattern: str = DEFAULT_PATTERN, detect_duplicates: bool = True) -> list[Move]:
    rules = rules or Rules.default()
    files = list_targets(folder)
    # 古い順に処理して、同一内容のファイルは最も古いものを「原本」として残す
    files.sort(key=lambda p: (p.stat().st_mtime, p.name))

    dup_of: dict[Path, Path] = {}
    if detect_duplicates:
        by_size: dict[int, list[Path]] = {}
        for p in files:
            by_size.setdefault(p.stat().st_size, []).append(p)
        for group in by_size.values():
            if len(group) < 2:
                continue
            seen: dict[str, Path] = {}
            for p in group:
                if p.stat().st_size == 0:
                    continue  # 空ファイルは重複扱いにしない
                digest = file_hash(p)
                if digest in seen:
                    dup_of[p] = seen[digest]
                else:
                    seen[digest] = p

    plan: list[Move] = []
    taken: set[Path] = set()
    seq_counter: dict[tuple[str, str], int] = {}
    for p in files:
        if p in dup_of:
            category, reason = DUP_DIR_NAME, f"重複（{dup_of[p].name} と同一内容）"
        else:
            category, reason = categorize(p.name, rules)
        date = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y%m%d")
        if rename and category != DUP_DIR_NAME:
            key = (category, date)
            seq_counter[key] = seq_counter.get(key, 0) + 1
            try:
                new_name = pattern.format(date=date, category=category, name=p.stem,
                                          seq=f"{seq_counter[key]:03d}", ext=p.suffix)
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(f"リネームパターンが不正です: {pattern}（使える項目: {{date}} {{category}} {{name}} {{seq}} {{ext}}）") from e
            new_name = sanitize(new_name) or p.name
        else:
            new_name = p.name
        dst = unique_path(folder / category / new_name, taken)
        taken.add(dst)
        plan.append(Move(p, dst, category, reason))
    return plan


# ---------------------------------------------------------------- 実行・復元
def execute(plan: list[Move], folder: Path) -> tuple[Path | None, int, list[str]]:
    """計画を実行し、(ログCSVのパス, 成功件数, エラー一覧) を返す。"""
    errors: list[str] = []
    done: list[Move] = []
    for m in plan:
        try:
            m.dst.parent.mkdir(parents=True, exist_ok=True)
            if m.dst.exists():
                raise FileExistsError("移動先に同名ファイルがあります")
            shutil.move(str(m.src), str(m.dst))
            done.append(m)
        except Exception as e:  # 1件の失敗で全体を止めない
            errors.append(f"{m.src.name}: {e}")
    log_path = None
    if done:
        log_dir = folder / LOG_DIR_NAME
        log_dir.mkdir(exist_ok=True)
        log_path = log_dir / f"log_{datetime.now():%Y%m%d_%H%M%S}.csv"
        with open(log_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["元のパス", "移動後のパス", "分類", "理由"])
            for m in done:
                w.writerow([str(m.src), str(m.dst), m.category, m.reason])
    return log_path, len(done), errors


def undo(log_path: Path) -> tuple[int, list[str]]:
    """ログに従って元の場所へ戻す。(復元件数, スキップ/エラー一覧) を返す。"""
    restored, problems = 0, []
    with open(log_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    created_dirs: set[Path] = set()
    for row in reversed(rows):
        src, dst = Path(row["元のパス"]), Path(row["移動後のパス"])
        if not dst.exists():
            problems.append(f"{dst.name}: 移動後のファイルが見つかりません（スキップ）")
        elif src.exists():
            problems.append(f"{src.name}: 元の場所に同名ファイルがあります（スキップ）")
        else:
            try:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(src))
                restored += 1
                created_dirs.add(dst.parent)
            except Exception as e:
                problems.append(f"{dst.name}: {e}")
    for d in created_dirs:  # 空になった分類フォルダだけ片付ける
        try:
            d.rmdir()
        except OSError:
            pass
    return restored, problems


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="フォルダ直下のファイルを種類別に仕分け・リネームします（既定はプレビューのみ）")
    ap.add_argument("folder", type=Path, nargs="?", help="整理するフォルダ")
    ap.add_argument("--run", action="store_true", help="実際に移動を実行する（指定しなければプレビューのみ）")
    ap.add_argument("--no-rename", action="store_true", help="リネームしない（仕分けのみ）")
    ap.add_argument("--no-dup", action="store_true", help="重複ファイルの検出をしない")
    ap.add_argument("--pattern", default=DEFAULT_PATTERN, help=f"リネームのパターン（既定 {DEFAULT_PATTERN}）")
    ap.add_argument("--rules", type=Path, help="ルールJSON（ext_rules / keyword_rules）")
    ap.add_argument("--undo", type=Path, help="指定した移動ログ(CSV)に従って元に戻す")
    args = ap.parse_args(argv)

    if args.undo:
        n, problems = undo(args.undo)
        print(f"{n}件を元に戻しました。")
        for p in problems:
            print(f"  ! {p}")
        return 0
    if not args.folder or not args.folder.is_dir():
        print("エラー: 整理するフォルダを指定してください。", file=sys.stderr)
        return 1
    rules = Rules.from_json(args.rules) if args.rules else Rules.default()
    try:
        plan = build_plan(args.folder, rules, rename=not args.no_rename, pattern=args.pattern,
                          detect_duplicates=not args.no_dup)
    except ValueError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    if not plan:
        print("対象ファイルがありません。")
        return 0
    for m in plan:
        print(f"[{m.category}] {m.src.name}  →  {m.dst.relative_to(args.folder)}   ({m.reason})")
    print(f"\n対象 {len(plan)}件")
    if not args.run:
        print("プレビューのみです。実行するには --run を付けてください。")
        return 0
    log, n, errors = execute(plan, args.folder)
    print(f"{n}件を移動しました。ログ: {log}")
    for e in errors:
        print(f"  ! {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
