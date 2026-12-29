"""Offline integrity checks for the memory engine. No model or network required."""

import unittest

import numpy as np

from yisheng import Engine


def encode(texts):
    return np.array([[1, 0] if "桥" in s else [0, 1] for s in texts], dtype=np.float32)


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.net = Engine(
            ":memory:",
            encode,
            lambda prompt, ctx: (self.queue.pop(0), [1, 1]),
            lambda day: [
                dict(subject="桥", quote=day + "的桥", source={"version": day})
            ],
        )

    def tearDown(self):
        self.net.db.close()

    def turn(self, day, text, *ops):
        self.queue.extend(ops)
        return self.net.observe(day, text)

    def test_changes(self):
        self.turn("2025-01-01", "桥在东", dict(a="好", m=[["桥在东", "桥在东"]]))
        self.turn(
            "2025-01-02", "下雨", dict(a="好", m=[["下雨", "下雨"]], sleep=["M1"])
        )
        self.assertEqual(self.net.nodes["M1"]["status"], "cold")
        self.turn(
            "2025-01-03",
            "桥",
            dict(a="好", wake=["M1"], idea=[["桥边下雨", "M1", "M2"]]),
        )
        self.assertEqual(self.net.nodes["M1"]["status"], "active")
        self.turn(
            "2025-01-04", "桥在西", dict(a="好", replace=[["M1", "桥在西", "桥在西"]])
        )
        self.assertEqual(self.net.nodes["M3"]["status"], "invalid")
        self.assertEqual(self.net.recall("桥")[0], "M4")
        self.assertFalse(
            {"M1", "M3"} & set(self.net.context("2025-01-04", "桥")["history"])
        )

    def test_fail_closed(self):
        self.turn(
            "2025-01-01",
            "你好",
            dict(
                a="好",
                m=[["猜测", "不存在"]],
                task=[["T1", "找", "待", "做", "paused", "O99"]],
            ),
        )
        self.assertEqual(self.net.nodes, {})
        self.assertEqual(self.net.data, {})

    def test_snapshot(self):
        self.turn(
            "2025-01-01",
            "查桥",
            dict(tool="lookup", arg="桥"),
            dict(a="好", task=[["T1", "桥", "查", "存", "paused", "O1_0"]]),
        )
        self.turn(
            "2025-02-01",
            "继续",
            dict(tool="card", arg="T1"),
            dict(a="好", task=[["T1", "桥", "已存", "", "done", "O1_0"]]),
        )
        self.assertEqual(self.net.data["CT1"]["front"], "2025-01-01的桥")
        self.assertEqual(self.net.data["T1"]["status"], "done")
        self.turn("2025-02-02", "继续", dict(tool="card", arg="T1"), dict(a="无需重做"))
        self.assertEqual(self.net.data["CT1"]["day"], "2025-02-01")


if __name__ == "__main__":
    unittest.main()
