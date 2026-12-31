"""Challenge cases use names and utterances outside the annual archive."""

import unittest

import numpy as np

from yisheng import ChineseSubjects, SubjectEngine


def encode(texts):
    # Deliberately make every pair equally similar.
    return np.ones((len(texts), 1), dtype=np.float32)


class SubjectTests(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.net = SubjectEngine(
            ":memory:",
            encode,
            lambda *_: (self.queue.pop(0), [0, 0]),
            lambda day: [],
            identify=ChineseSubjects(["小余", "小俞"]),
        )
        self.addCleanup(self.net.close)

    def turn(self, user, **decision):
        self.queue.append({"a": "ok", **decision})
        self.net.observe("2026-01-01", user)

    def seed(self, user):
        self.turn(user, m=[[user, user]])

    def test_association_without_merging(self):
        self.seed("小余今天很累")
        self.turn("小俞今天很累", replace=[["M1", "小余今天很累", "小俞今天很累"]])
        self.assertEqual(self.net.recall("累"), ["M1", "M2"])
        history = self.net.context("2026-01-01", "累")["history"]
        self.assertEqual([v["subject"] for v in history.values()], ["小余", "小俞"])
        self.assertEqual(history["M2"]["text"], "小俞今天很累")
        self.turn("收到", idea=[["小余最近很累", "M1", "M2"]])
        self.assertNotIn("M3", self.net.nodes)

    def test_me_and_you(self):
        self.seed("我上早班")
        self.turn("你上晚班", replace=[["M1", "用户上晚班", "你上晚班"]])
        self.assertEqual(self.net.nodes["M1"]["status"], "active")
        self.assertEqual(self.net.nodes["M2"]["text"], "你上晚班")

    def test_uncertain_and_clipped(self):
        self.seed("小余上早班")
        for sentence, ev in [
            ("他上晚班", "他上晚班"),
            ("小余和小俞上晚班", "小余和小俞上晚班"),
            ("小俞说小余上晚班", "小余上晚班"),
            ("小余最近很累", "小余最近很累"),
            ("小余上晚班", "晚班"),
            ("小余的朋友上夜班", "小余的朋友上夜班"),
        ]:
            with self.subTest(sentence=sentence):
                self.turn(sentence, replace=[["M1", "小余上晚班", ev]])
                self.assertEqual(self.net.nodes["M1"]["status"], "active")
                self.assertEqual(self.net.nodes[f"M{self.net.n}"]["text"], sentence)

    def test_valid_correction_invalidates_idea(self):
        self.seed("小余上早班")
        self.seed("小余仍然上早班")
        self.turn("嗯", idea=[["小余最近上早班", "M1", "M2"]])
        self.turn("小俞上夜班", replace=[["M1", "小余上夜班", "小俞上夜班"]])
        self.assertEqual(self.net.nodes["M3"]["status"], "active")
        self.turn("小余改上夜班", replace=[["M1", "小俞上夜班", "小余改上夜班"]])
        self.assertEqual(self.net.nodes["M3"]["status"], "invalid")
        self.assertEqual(self.net.nodes["M1"]["next"], "M5")
        self.assertEqual(self.net.nodes["M5"]["text"], "小余改上夜班")

    def test_bad_evidence_and_legacy_summary(self):
        self.turn("小余上早班", m=[["小俞上早班", "小余上早班"], ["伪造", "缺失"]])
        self.assertEqual(self.net.nodes["M1"]["text"], "小余上早班")
        self.assertNotIn("M2", self.net.nodes)
        self.net.nodes["M1"]["text"] = "小俞上早班"
        ctx = self.net.context("2026-01-01", "小余")
        self.assertEqual(ctx["history"]["M1"]["text"], "小余上早班")
        self.assertEqual(self.net.nodes["M1"]["text"], "小俞上早班")

    def test_tool_read_and_reopen(self):
        import json
        import zlib
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from yisheng import WindowedEngine

        with TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.db"
            with WindowedEngine(
                path,
                encode,
                lambda *_: ({"a": "ok", "m": [["小余上夜班", "小俞上夜班"]]}, [0, 0]),
                None,
            ) as net:
                net.observe("2026-01-01", "小俞上夜班")
            self.queue.extend([{"tool": "find", "arg": "夜班"}, {"a": "ok"}])
            with SubjectEngine(
                path, encode, self.net.generate, None, identify=self.net.identify
            ) as net:
                net.observe("2026-01-02", "1月小俞上什么班？")
                trace = json.loads(
                    zlib.decompress(
                        net.db.execute("SELECT trace FROM runs WHERE n=2").fetchone()[0]
                    )
                )
                for history in (
                    trace["context"]["history"],
                    trace["context"]["tools"][0][2],
                ):
                    self.assertEqual(history["M1"]["text"], "小俞上夜班")
                    self.assertTrue(history["M1"]["summary_conflict"])
                self.assertEqual(net.nodes["M1"]["text"], "小余上夜班")

    def test_different_plant_and_project(self):
        for a, b in [
            ("小余来看我的菊花，叶子黄了", "小俞来看我的水仙，叶子黄了"),
            ("竹林项目延期", "山谷项目延期"),
        ]:
            self.assertNotEqual(self.net.identify(a), self.net.identify(b))
