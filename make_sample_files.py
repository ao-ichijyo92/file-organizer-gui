"""動作確認用の「散らかったダウンロードフォルダ」（sample_downloads/）を作るスクリプト。

ファイル名・中身はすべて架空のダミーです。実行するたびに作り直します。
"""
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent / "sample_downloads"

FILES = [  # (ファイル名, 中身, 更新日)
    ("請求書_サンプル商事_202611.pdf", "dummy invoice 1", "2026-11-05"),
    ("請求書_架空工業_202611.pdf", "dummy invoice 2", "2026-11-12"),
    ("見積書_テスト食品.xlsx", "dummy estimate", "2026-11-08"),
    ("契約書_ダミー物産_v2.docx", "dummy contract", "2026-10-30"),
    ("領収書_20261101.jpg", "dummy receipt image", "2026-11-01"),
    ("議事録_定例会議.txt", "dummy minutes", "2026-11-18"),
    ("IMG_0001.jpg", "photo-a", "2026-11-03"),
    ("IMG_0002.jpg", "photo-b", "2026-11-03"),
    ("IMG_0002 (コピー).jpg", "photo-b", "2026-11-04"),  # IMG_0002 と同一内容（重複）
    ("スクリーンショット.png", "screenshot", "2026-11-20"),
    ("売上データ_10月.csv", "date,sales\n2026-10-01,100\n", "2026-11-02"),
    ("売上データ_10月のコピー.csv", "date,sales\n2026-10-01,100\n", "2026-11-09"),  # 重複
    ("提案資料.pptx", "dummy slides", "2026-11-15"),
    ("メモ.txt", "memo", "2026-11-22"),
    ("backup.zip", "dummy zip", "2026-10-20"),
    ("setup_tool.exe", "dummy exe", "2026-11-11"),
    ("README_old.md", "old readme", "2026-09-30"),
    ("無題のドキュメント.docx", "untitled", "2026-11-25"),
]


def main() -> None:
    if BASE.exists():
        shutil.rmtree(BASE)
    BASE.mkdir()
    for name, content, day in FILES:
        p = BASE / name
        p.write_text(content, encoding="utf-8")
        ts = time.mktime(datetime.strptime(day, "%Y-%m-%d").timetuple())
        os.utime(p, (ts, ts))
    print(f"作成しました: {BASE}（{len(FILES)}ファイル）")


if __name__ == "__main__":
    main()
