import unittest

from experiments.stage11_scope import OUT, apply, days, outcome
from experiments.stage11_scope_audit import dated
from experiments.stage11_scope_score import read


class ScopeTests(unittest.TestCase):
    def test_archive(self):
        for name in ("trace", "paired"):
            steps = read(OUT / f"{name}.json")["steps"]
            self.assertEqual([s["text"] for s in steps], days())
            book = {}
            for day, s in enumerate(steps, 1):
                self.assertTrue(all(book[k]["day"] < day for k in s["reviews"]))
                apply(book, day, s)
            universal = [
                x for x in book.values() if x["day"] == 23 and x["quantifier"] == "总"
            ]
            self.assertEqual(len(universal), 1)
            self.assertIn(27, [row[0] for row in universal[0]["log"]])
            self.assertEqual(universal[0]["status"], "待确认")

    def test_dates(self):
        self.assertNotEqual(dated("今晚", 2), dated("今晚", 19))

    def test_evidence_and_veto(self):
        for a in ("否定", "限定", "演变"):
            raw = {"action": a, "quote": "换班", "updated": "换到白班"}
            r = {"judge": {"response": raw}, "check": {"response": {"ok": True}}}
            self.assertEqual(outcome(r, "已经换班"), a)
            self.assertEqual(outcome(r, "无关"), "证据不足")
            r["check"]["response"]["ok"] = False
            self.assertEqual(outcome(r, "已经换班"), "证据不足")

    def test_preserve_source(self):
        book = {}
        for day, s in enumerate(read(OUT / "trace.json")["steps"], 1):
            apply(book, day, s)
        self.assertIn("夜班", book["S16"]["claim"])
        self.assertEqual(book["S16"]["log"][-1][:2], [18, "演变"])
        self.assertIn("白班", book["S16"]["log"][-1][2])
