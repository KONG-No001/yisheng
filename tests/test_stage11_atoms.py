import unittest

from experiments.stage11_atoms import add, apply, hits, settle
from experiments.stage11_atoms_score import GROUPS, audit


class AtomTests(unittest.TestCase):
    def test_archives(self):
        for key in GROUPS:
            stats, _ = audit(key)
            self.assertEqual(stats[1], sum(stats[2:5]))

    def test_direction(self):
        for verdict, side in [("成立", "support"), ("不成立", "against")]:
            r = {"response": {"verdict": verdict}}
            self.assertEqual(settle(r, {side: "原话"}), verdict)
            self.assertEqual(
                settle(r, {"against" if side == "support" else "support": "原话"}),
                "待确认",
            )

    def test_revision_preserves_original(self):
        book = {}
        add(book, 1, "因为下雨", "出门")
        step = {
            "text": "不是下雨，是大风",
            "writer": {"response": {"items": []}},
            "support": {"response": {"hits": [["A1", "不存在"], ["A2", "大风"]]}},
            "against": {"response": {"hits": [["A1", "不是下雨"]]}},
            "reviews": {
                "A1": {
                    "judge": {"response": {"verdict": "不成立"}},
                    "revision": {"response": {"claim": "因为大风", "quote": "是大风"}},
                    "check": {"response": {"verdict": "成立"}},
                }
            },
        }
        self.assertEqual(hits(step, book), {"A1": {"against": "不是下雨"}})
        apply(book, 2, step)
        self.assertEqual(book["A1"]["status"], "不成立")
        self.assertEqual(book["A2"]["parent"], "A1")
        self.assertEqual(book["A2"]["status"], "成立")
