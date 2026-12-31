import unittest

from yisheng.cognition import Cognition


class CognitionTests(unittest.TestCase):
    def test_invalid_update_is_atomic(self):
        c = Cognition()
        for refs in ([2], [True], [1, 1], []):
            with self.assertRaises(ValueError):
                c.observe(
                    "原话",
                    lambda _, refs=refs: {
                        "state": "推断",
                        "claim": "猜测",
                        "why": "测试",
                        "refs": refs,
                    },
                )
        self.assertEqual(c.context()["原话"], {})

    def test_versions(self):
        c = Cognition()
        c.observe(
            "有人说没改，也有人说改了",
            lambda _: {
                "state": "冲突",
                "claim": "未定",
                "why": "同一轮转述两种说法",
                "refs": [1],
                "against": [1],
            },
        )
        c.observe("无关", lambda _: {})
        c.observe(
            "已改",
            lambda _: {
                "state": "确认",
                "claim": "已改",
                "why": "明确通知",
                "refs": [3],
            },
        )
        self.assertIsNone(c.at(0))
        self.assertEqual(c.at(2)["claim"], "未定")
        self.assertEqual(c.at()["v"], 2)
        c.at()["refs"].clear()
        self.assertEqual(c.at()["refs"], [3])

    def test_restore(self):
        from experiments.stage11_qa import snapshots

        views = snapshots()
        self.assertEqual(sum(len(v["原话"]) for v in views.values()), 25)
        self.assertEqual(views["yao"]["最新认知"]["turn"], 6)
