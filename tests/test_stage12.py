import unittest
from unittest.mock import patch

from experiments import stage12_graph as graph
from experiments.stage12_score import OUT, compute, read, shadow
from experiments.stage12_vectors import load


class Stage12Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes, cls.groups, _ = compute()

    def test_month_and_sources(self):
        self.assertEqual(len(load()), 30)
        for g in self.groups.values():
            for key in g["edges"]:
                a, b = [self.nodes[k] for k in key.split("-")]
                self.assertLess(a["day"], b["day"])
                self.assertTrue(graph.eligible(a, b))
            for day, prefix, source, _, _, _, ident in g["predictions"]:
                self.assertLess(source, day)
                self.assertEqual(source, self.nodes[ident]["day"])
                self.assertTrue(load()[day - 1]["text"].startswith(prefix))

    def test_isolation(self):
        a = next(iter(self.nodes.values()))
        for field in ("who", "kind", "sign"):
            self.assertFalse(graph.eligible(a, {**a, field: "other"}))
        d = self.groups["D"]
        self.assertEqual(self.groups["C"]["edges"], d["edges"])
        self.assertEqual(self.groups["C"]["predictions"], d["predictions"])
        self.assertEqual(len(d["inference"]["tentative"]), 1)
        self.assertEqual(len(d["inference"]["direct"]), 0)
        self.assertEqual(len(d["recalls"]), 1)
        self.assertEqual(d["recalls"][0][:2], [1, 28])
        self.assertEqual(shadow(["a-b", "b-c"]), [("a", "c")])

    def test_future_cannot_change_past(self):
        rows = []
        for tag, x in graph.stream():
            rows.append((tag, x))
            if tag == "full" and x and x[0]["day"] == 19:
                break
        with patch.object(graph, "stream", return_value=iter(rows)):
            d = graph.replay("D", read(OUT / "links.json"), read(OUT / "reverse.json"))
        later = self.groups["D"]
        self.assertEqual(
            d["edges"],
            {
                k: v
                for k, v in later["edges"].items()
                if self.nodes[k.split("-")[1]]["day"] <= 19
            },
        )
        self.assertEqual(d["derived"], [x for x in later["derived"] if x[0] <= 19])
