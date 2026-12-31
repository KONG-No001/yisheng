import unittest

from yisheng.pending import PendingGraph


class PendingTests(unittest.TestCase):
    def setUp(self):
        self.book = PendingGraph()
        self.edge = ["C2", "撤销", "C1"]
        self.book.append("周一", {"nodes": [["C1", "周一开会", "周一"]]}, [])
        self.book.append(
            "好像有误",
            {"nodes": [["C2", "日期可能有误", "有误"]], "edges": [self.edge]},
            [("证据不足", "")],
        )

    def test_delayed_withdrawal(self):
        before = self.book.at()
        self.book.append("周一说错了", {}, [("成立", "说错了")])
        self.assertEqual(self.book.at(2), before)
        self.assertEqual(before["pending"], [self.edge])
        self.assertEqual(before["edges"], [])
        self.assertNotIn("withdrawn", before["nodes"]["C1"])
        self.assertEqual(self.book.at()["nodes"]["C1"]["withdrawn"], 3)
        self.assertEqual(self.book.at()["edges"], [self.edge])
        self.assertEqual(self.book.at(1)["pending"], [])

    def test_invalid_batch_atomic(self):
        for batch in (
            [],
            [("成立", "周一")],
            [("成立", "")],
            [("也许", "")],
            [("证据不足", "")] * 2,
        ):
            with self.assertRaises(ValueError):
                self.book.append("下雨", {}, batch)
            self.assertEqual(len(self.book.graph.quotes()), 2)
            self.assertEqual(len(self.book.history[tuple(self.edge)]), 1)

    def test_reject_does_not_erase_fact(self):
        self.book.append("下雨", {}, [("证据不足", "")])
        self.book.append("日期没错", {}, [("不成立", "日期没错")])
        self.book.append("散会", {}, [])
        self.assertEqual(self.book.at()["rejected"], [self.edge])
        self.assertEqual(self.book.at()["pending"], [])
        self.assertNotIn("withdrawn", self.book.at()["nodes"]["C1"])
