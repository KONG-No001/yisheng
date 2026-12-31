import unittest

from yisheng.identity import CheckedIdentityBook, IdentityBook


class IdentityTest(unittest.TestCase):
    def test_empty_then_mismatched_link(self):
        book = CheckedIdentityBook()
        self.assertFalse(book.names)
        first = book.apply(1, "肖扬来访", {"肖扬": [0, "访客", ""]})[0]
        second = book.apply(2, "肖阳来访", {"肖阳": [1, "访客", ""]})[0]
        third = book.apply(3, "肖扬又来访", {"肖扬": [2, "访客", ""]})[0]
        self.assertFalse(second["accepted_link"])
        self.assertNotEqual(first["id"], second["id"])
        self.assertFalse(third["accepted_link"])
        self.assertEqual(third["previous"], 1)
        with self.assertRaises(ValueError):
            book.apply(5, "", {})

    def test_self_and_project(self):
        b = CheckedIdentityBook()
        b.apply(1, "我去看了展览", {"我": [0, "本人", ""]})
        b.apply(2, "海燕项目在推进", {"海燕": [0, "其他", ""]})
        b.apply(3, "我刚下班", {"人物": {}, "虚构": [0, "说话人", ""]})
        self.assertEqual(b.names, {})
        b.apply(4, "海燕过来玩", {"海燕": [0, "访客", ""]})
        self.assertEqual(b.names, {1: "海燕"})

    def test_shift_validation(self):
        b = CheckedIdentityBook()
        b.apply(1, "阿罗值夜班", {"阿罗": [0, "本人", "夜班"]})
        b.apply(2, "阿罗从夜班改为白班", {"阿罗": [1, "本人", "白班"]})
        b.apply(3, "阿罗是白班吗？", {"阿罗": [1, "本人", "白班"]})
        b.apply(4, "阿罗可能是白班", {"阿罗": [1, "本人", "白班"]})
        self.assertEqual(b.shifts, {1: 1})
        e = b.apply(
            5, "排班表公布，阿罗改上白班，下班早", {"阿罗": [1, "本人", "白班"]}
        )[0]
        self.assertEqual(e["previous_shift"], 1)
        self.assertEqual(e["previous"], 4)
        self.assertEqual(b.shifts, {1: 5})

    def test_legacy_replay(self):
        book = IdentityBook()
        item = book.apply(1, "我过来了", {"我": [0, "本人", ""]})[0]
        self.assertEqual(item["name"], "我")
        item = book.apply(2, "排班表上余姐是早班", {"余姐": [0, "本人", "早班"]})[0]
        self.assertIn("uncertain_shift", item)

    def test_resume_and_empty_start(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from experiments import stage10_year as year

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "stage8").mkdir()
            fixture = [
                ["2025-01-01", "小麦上早班。"],
                ["2025-01-02", "今天工作很忙。"],
                ["2025-01-03", "小麦换上晚班。"],
            ]
            (root / "stage8/inputs.json").write_text(
                json.dumps(fixture), encoding="utf8"
            )
            contexts = []

            def echo(client, model, ctx):
                contexts.append(json.loads(json.dumps(ctx)))
                if len(contexts) == 2:
                    raise RuntimeError("interruption")
                return [
                    {"小麦": [0, "本人", "早班"]},
                    {},
                    {},
                    {"小麦": [1, "本人", "晚班"]},
                ][len(contexts) - 1], [0, 0]

            p = root / "check.db"
            with (
                patch.object(year, "ROOT", root),
                patch.object(year, "call", echo),
                patch("builtins.print"),
            ):
                with self.assertRaises(RuntimeError):
                    year.run(None, "fake", p)
                year.run(None, "fake", p)
                self.assertEqual(contexts[0]["人物"], {})
                self.assertEqual(contexts[1]["人物"], {"1": "小麦"})
                self.assertEqual(contexts[1], contexts[2])
                self.assertEqual(contexts[3]["前文"], fixture[:2])
                year.run(None, "fake", p)
                self.assertEqual(len(contexts), 4)
                with self.assertRaises(ValueError):
                    year.run(None, "fake", p, checked=True)
