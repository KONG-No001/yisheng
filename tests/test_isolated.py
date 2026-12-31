import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from yisheng.isolated import IsolatedEngine, shift_state
from yisheng.subject_index import SubjectIndex


def open_store(path=":memory:"):
    return IsolatedEngine(
        path,
        lambda texts: np.ones((len(texts), 2), dtype=np.float32),
        lambda *_: ({"a": "好"}, {}),
        lambda _: [],
    )


class IsolatedTest(unittest.TestCase):
    def test_different_people_restart_and_conflicts(self):
        with TemporaryDirectory() as f:
            p = Path(f) / "example.db"
            with open_store(p) as e:
                e.observe("2025-01-01", "1月排班表出来了，苏禾现在上早班。")
                e.observe("2025-01-02", "1月排班表出来了，苏河现在上夜班。")
            with open_store(p) as e:
                old = next(k for k, m in e.nodes.items() if m.get("subject") == "苏河")
                quote = "2月排班表出来了，苏禾现在上晚班。"
                e.generate = lambda *_: (
                    {
                        "a": "好",
                        "replace": [[old, "苏河换晚班", quote]],
                        "m": [["苏河白班", quote]],
                    },
                    {},
                )
                e.observe("2025-02-01", quote)
                self.assertNotIn("next", e.nodes[old])
                self.assertFalse(any("苏河白班" in m["text"] for m in e.nodes.values()))
                ix = SubjectIndex(e)
                self.assertEqual(list(ix.recall("苏河现在上什么班？", 2025)), [old])
                self.assertIn(
                    "早班", next(iter(ix.recall("苏禾1月排班", 2025).values()))
                )
                self.assertEqual(len(ix.recall("苏禾和苏河最近排班", 2025)), 2)
                self.assertFalse(ix.recall("他上什么班？", 2025))
                self.assertFalse(ix.recall("王五最近排班", 2025))
                self.assertFalse(ix.recall("苏禾最近排班", 2025, 0))
                e.observe("2025-03-01", "1月排班表出来了，苏禾现在上白班。")
                self.assertIn(
                    "晚班",
                    next(
                        iter(
                            SubjectIndex(e).recall("苏禾现在上什么班？", 2025).values()
                        )
                    ),
                )
                with self.assertRaises(RuntimeError):
                    ix.recall("苏禾现在上什么班？", 2025)

    def test_chinese_month(self):
        with open_store() as e:
            for m, shift in enumerate(["早班", "晚班", "早班", "白班", "晚班"], 1):
                e.observe(f"2025-{m:02}-01", f"{m}月排班表出来了，齐宁现在上{shift}。")
            result = SubjectIndex(e).recall("一月份齐宁上什么班？", 2025)
            self.assertEqual(len(result), 1)
            self.assertIn("1月排班表", next(iter(result.values())))

    def test_ambiguous(self):
        for text in [
            "他现在上白班。",
            "听说齐宁现在上白班。",
            "齐宁现在上白班吗？",
            "齐宁和齐凝今天上白班。",
            "齐宁之前上早班，现在上晚班。",
            "齐宁打算上早班。",
            "齐宁说齐凝上晚班。",
            "齐宁说他姐姐上夜班。",
            "齐宁没上夜班。",
        ]:
            self.assertIsNone(shift_state("2025-01-02", text), text)

    def test_different_attribute_does_not_overwrite(self):
        with open_store() as e:
            e.observe("2025-01-02", "齐宁现在上白班。")
            old = next(k for k, m in e.nodes.items() if m.get("subject") == "齐宁")
            q = "齐宁说他今天很累。"
            e.generate = lambda *_: ({"a": "好", "replace": [[old, q, q]]}, {})
            e.observe("2025-01-03", q)
            self.assertNotIn("next", e.nodes[old])
            self.assertEqual(
                list(SubjectIndex(e).recall("齐宁现在上什么班？", 2025)), [old]
            )
