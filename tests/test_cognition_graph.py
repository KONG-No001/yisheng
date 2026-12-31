import unittest

from yisheng.cognition_graph import CognitiveGraph


class GraphTest(unittest.TestCase):
    def test_history(self):
        g = CognitiveGraph()
        g.append("甲和乙", {"nodes": [["C1", "甲", "甲"], ["C2", "乙", "乙"]]})
        g.append(
            "丙",
            {
                "nodes": [["C3", "丙", "丙"]],
                "edges": [["C3", "反驳", "C1"], ["C3", "限定", "C2"]],
            },
        )
        self.assertEqual(g.linked("C1")["反驳"][0]["id"], "C3")
        g.append("丁", {"nodes": [["C4", "丁", "丁"]], "edges": [["C4", "撤销", "C3"]]})
        self.assertEqual(g.at(1)["edges"], [])
        self.assertEqual(g.linked("C2", 2)["限定"][0]["id"], "C3")
        self.assertFalse(g.linked("C1")["反驳"])
        self.assertNotIn("withdrawn", g.at(2)["nodes"]["C3"])
        g.append("戊", {"nodes": [["C5", "戊", "戊"]], "edges": [["C5", "撤销", "C4"]]})
        self.assertEqual(g.at()["nodes"]["C3"]["withdrawn"], 3)

    def test_invalid_write(self):
        g = CognitiveGraph()
        for data in [
            {"nodes": [["C1", "甲", "乙"]]},
            {"nodes": [["C1", "甲", "甲"]], "edges": [["C1", "支持", "C1"]]},
        ]:
            with self.assertRaises(ValueError):
                g.append("甲", data)
        self.assertFalse(g.quotes())

    def test_corpus(self):
        from experiments.stage11_graph_qa import graphs

        books = graphs()
        self.assertEqual(sum(len(b.quotes()) for b in books.values()), 25)
        self.assertEqual(sum(len(b.at()["nodes"]) for b in books.values()), 34)
        self.assertEqual(sum(len(b.at()["edges"]) for b in books.values()), 44)
