import unittest

from experiments.stage12_lineage_qa import grounded
from experiments.stage12_replay import materialize
from yisheng.provenance import Ledger


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.b = Ledger()
        self.b.observe("a", 1, "我今天想听听看法")
        self.b.derive("h", 1, "我总想听建议", ["a"])
        self.b.derive("s", 2, "我一直希望获得建议", ["h"])
        self.b.derive("t", 2, "我很需要建议", ["s", "h"])

    def test_no_self_vote(self):
        for k in ["a", "s", "t"]:
            self.b.review("h", k, self.b.nodes[k].text, "支持", True)
        self.b.observe("again", 3, self.b.nodes["a"].text)
        self.b.review("h", "again", self.b.nodes["a"].text, "支持", True)
        self.assertFalse(self.b.visible("h"))
        self.assertEqual(self.b.sources("t"), {"a"})

    def test_revocation(self):
        self.b.observe("b", 3, "我明确想听建议")
        self.b.review("h", "b", "明确想听建议", "支持", True)
        self.assertEqual(self.b.sources("h"), {"a", "b"})
        self.assertFalse(self.b.visible("t"))
        self.b.observe("c", 4, "这次不用给我建议")
        e = self.b.review("h", "c", "不用给我建议", "反驳", True, "这次用户不需要建议")
        self.assertEqual(e["invalidated"], ["h", "s", "t"])
        self.assertTrue(self.b.visible("h", 3))
        self.assertFalse(self.b.visible("h", 4))
        self.assertFalse(self.b.visible("h@4", 3))
        self.assertEqual(self.b.sources("h@4"), {"c"})
        self.assertEqual(self.b.state("a"), "原话")

    def test_missing_quote(self):
        self.b.observe("z", 3, "你好")
        self.b.review("h", "z", "猜测", "反驳", True)
        self.assertEqual(self.b.state("h"), "隔离")

    def test_d_replay(self):
        book = materialize("guard")
        self.assertEqual(book.sources("D4f2-19f2"), {"d4", "d19"})
        self.assertFalse(book.visible("D4f2-19f2"))
        self.assertEqual(book.state("H09", 8), "隔离")
        self.assertEqual(book.state("H09", 15), "已验证")
        self.assertFalse(grounded(book, 19, ["H10"]))
        self.assertEqual(len(grounded(book, 25, ["H01", "H02"])), 1)
        old = materialize("legacy")
        self.assertTrue(old.visible("H10.2", 19))
        self.assertFalse(old.visible("H10.2", 20))
        self.assertTrue(old.visible("H03", 30))
