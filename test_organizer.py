"""organizer.py の動作テスト。実行: python -m unittest -v test_organizer"""
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

import organizer as org


def make(folder: Path, name: str, content: bytes = b"x", when: str = "2026-11-10") -> Path:
    p = folder / name
    p.write_bytes(content)
    ts = time.mktime(datetime.strptime(when, "%Y-%m-%d").timetuple())
    os.utime(p, (ts, ts))
    return p


class OrganizerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_categorize_keyword_beats_extension(self):
        r = org.Rules.default()
        self.assertEqual(org.categorize("請求書_A社.pdf", r)[0], "請求書")
        self.assertEqual(org.categorize("report.PDF", r)[0], "PDF")
        self.assertEqual(org.categorize("photo.JPG", r)[0], "画像")
        self.assertEqual(org.categorize("unknown.xyz", r)[0], "その他")

    def test_preview_does_not_touch_files(self):
        make(self.dir, "a.pdf")
        before = sorted(p.name for p in self.dir.iterdir())
        org.build_plan(self.dir)
        self.assertEqual(before, sorted(p.name for p in self.dir.iterdir()))

    def test_rename_pattern_and_seq(self):
        make(self.dir, "one.png", b"1")
        make(self.dir, "two.png", b"2")
        plan = org.build_plan(self.dir, pattern="{category}_{date}_{seq}{ext}")
        self.assertEqual(sorted(m.dst.name for m in plan), ["画像_20261110_001.png", "画像_20261110_002.png"])

    def test_no_overwrite_on_name_collision(self):
        (self.dir / "PDF").mkdir()
        make(self.dir / "PDF", "20261110_a.pdf", b"existing")
        make(self.dir, "a.pdf", b"new")
        plan = org.build_plan(self.dir)
        self.assertEqual(plan[0].dst.name, "20261110_a_2.pdf")
        org.execute(plan, self.dir)
        self.assertEqual((self.dir / "PDF" / "20261110_a.pdf").read_bytes(), b"existing")

    def test_duplicates_keep_oldest(self):
        make(self.dir, "orig.txt", b"same content", "2026-10-01")
        make(self.dir, "copy.txt", b"same content", "2026-11-01")
        plan = {m.src.name: m for m in org.build_plan(self.dir)}
        self.assertEqual(plan["orig.txt"].category, "テキスト")
        self.assertEqual(plan["copy.txt"].category, org.DUP_DIR_NAME)

    def test_empty_files_are_not_duplicates(self):
        make(self.dir, "a.txt", b"")
        make(self.dir, "b.txt", b"")
        self.assertTrue(all(m.category == "テキスト" for m in org.build_plan(self.dir)))

    def test_execute_then_undo_restores_everything(self):
        names = ["請求書_A.pdf", "memo.txt", "pic.jpg", "data.xyz"]
        for i, n in enumerate(names):
            make(self.dir, n, str(i).encode())
        plan = org.build_plan(self.dir)
        log, n, errors = org.execute(plan, self.dir)
        self.assertEqual((n, errors), (4, []))
        self.assertEqual([p.name for p in self.dir.iterdir() if p.is_file()], [])
        restored, problems = org.undo(log)
        self.assertEqual((restored, problems), (4, []))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir() if p.is_file()), sorted(names))
        # 空になった分類フォルダは片付けられる（ログフォルダのみ残る）
        self.assertEqual([p.name for p in self.dir.iterdir() if p.is_dir()], [org.LOG_DIR_NAME])

    def test_undo_skips_when_original_path_taken(self):
        make(self.dir, "a.txt", b"1")
        log, _, _ = org.execute(org.build_plan(self.dir), self.dir)
        make(self.dir, "a.txt", b"occupied")
        restored, problems = org.undo(log)
        self.assertEqual(restored, 0)
        self.assertEqual(len(problems), 1)
        self.assertEqual((self.dir / "a.txt").read_bytes(), b"occupied")

    def test_hidden_and_temp_files_ignored(self):
        make(self.dir, ".hidden", b"x")
        make(self.dir, "~$temp.xlsx", b"x")
        make(self.dir, "desktop.ini", b"x")
        self.assertEqual(org.build_plan(self.dir), [])

    def test_invalid_pattern_raises(self):
        make(self.dir, "a.txt")
        with self.assertRaises(ValueError):
            org.build_plan(self.dir, pattern="{unknown}{ext}")

    def test_invalid_filename_chars_sanitized(self):
        self.assertEqual(org.sanitize('a:b*c?.txt'), "a_b_c_.txt")


if __name__ == "__main__":
    unittest.main()
