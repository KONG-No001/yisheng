import unittest

import numpy as np

from yisheng import WindowedEngine
from yisheng.windowed import requested_month


def encode(texts):
    return np.array([[1, 0] if "桥" in t else [0, 1] for t in texts], dtype=np.float32)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.net = WindowedEngine(
            ":memory:", encode, lambda *args: (self.queue.pop(0), [1, 1]), None
        )
        self.addCleanup(self.net.close)

    def test_historical_evidence_and_current_state(self):
        self.queue.extend(
            [
                {"a": "好", "m": [["位置在东", "桥在东"]]},
                {"a": "好", "replace": [["M1", "桥在西", "桥在西"]]},
                {"a": "好", "replace": [["M2", "桥在南", "桥在南"]]},
            ]
        )
        for day, text in zip(
            ["2025-01-01", "2025-01-02", "2025-02-01"], ["桥在东", "桥在西", "桥在南"]
        ):
            self.net.observe(day, text)
        day = "2025-02-02"
        ctx = self.net.context(day, "今年1月桥在哪里")
        self.assertEqual(list(ctx["history"]), ["M1", "M2"])
        self.assertEqual(self.net.find(day, "今年1月", "桥"), ["M1", "M2"])
        self.assertEqual(self.net.recall("桥"), ["M3"])
        self.assertEqual(
            self.net.context(day, "第一条消息")["first_message"]["quote"], "桥在东"
        )
        self.assertNotIn("first_message", ctx)

    def test_month(self):
        day = "2026-01-01"
        self.assertEqual(requested_month(day, "12月"), "2025-12")
        self.assertEqual(requested_month(day, "2024年10月"), "2024-10")
        self.assertIsNone(requested_month(day, "3个月前"))

    def test_work_and_receipt(self):
        data = self.net.data
        for i in range(1, 9):
            data[f"T{i}"] = {
                "day": f"2025-01-0{i}",
                "goal": "桥",
                "todo": "存",
                "status": "paused",
                "ref": f"O{i}",
            }
        day = "2025-09-01"
        self.assertEqual(list(self.net.working(day, "T1 桥")), ["T1", "T8", "T7", "T6"])
        data["CT8"] = {"day": day, "ref": "O8"}
        self.assertEqual(next(iter(self.net.working(day, "继续"))), "T7")
        self.assertEqual(self.net.working(day, "T8")["T8"]["status"], "done")
        self.assertEqual(data["T8"]["status"], "paused")
        self.assertEqual(self.net.context(day, "继续")["next_task_id"], "T9")
