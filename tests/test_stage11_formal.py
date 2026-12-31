import unittest

from experiments.stage11_formal_score import OUT, induce, read, replay
from yisheng.temporal_logic import Interval, Logic


class FormalTests(unittest.TestCase):
    def setUp(self):
        self.db = Logic(read(OUT / "rules.json"))

    def add(self, day, sign=None, who="甲"):
        self.db.add(("C", who, "活动", "阅读", "+", day), {})
        if sign:
            self.db.add(("R", who, "需求", "陪伴", sign, day), {})
        self.db.close()

    def query(self, a, b):
        return self.db.quantify(
            "甲", ("活动", "阅读"), ("需求", "陪伴", "+"), Interval(a, b)
        )

    def test_window_and_missing(self):
        self.add(1, "+")
        self.add(2)
        self.add(3, "-")
        self.assertEqual(self.query(1, 1)["forall"], "成立")
        self.assertEqual(self.query(1, 2)["forall"], "未知")
        self.assertEqual(self.query(1, 3)["forall"], "不成立")
        self.assertEqual(self.query(1, 3)["exists"], "成立")
        self.assertEqual(self.query(3, 3)["exists"], "不成立")
        self.assertEqual(self.query(4, 5)["forall"], "未知")
        self.assertEqual(len(self.db.index["contrast"]), 1)
        self.assertFalse(induce(self.db, [("C", "甲", "活动", "阅读", "+")], 4))

    def test_join_and_termination(self):
        self.add(1, "+")
        self.add(2, "+", "乙")
        self.assertFalse(self.db.index["repeat"])
        self.add(3, "+")
        self.db.close()
        self.assertEqual(len(self.db.index["repeat"]), 1)
        self.assertEqual(next(iter(self.db.index["repeat"]))[-2:], (1, 3))

    def test_state(self):
        for d, v in [(1, "东"), (2, "西")]:
            self.db.add(("S", "甲", "方向", v, "+", d), {})
        self.db.close()
        self.assertIn(("change", "甲", "方向", "东", "西", 1, 2), self.db.proof)

    def test_unknown_variable(self):
        with self.assertRaises(ValueError):
            Logic([{"if": [["p", "?x"]], "then": ["q", "?y"]}])

    def test_no_future_proofs(self):
        for d in replay("typed", True)["days"]:
            for pred in d["predictions"]:
                for _, _, dates in pred[4]:
                    self.assertLess(max(dates), d["day"])
