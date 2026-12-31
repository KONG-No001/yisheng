import unittest

import numpy as np

from yisheng.experience import ExperienceEngine
from yisheng.hybrid import HybridIndex, window


class HybridTest(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(window("今年2月", 2025), "2025-02")
        self.assertEqual(window("2024年2月29号", 2025), "2024-02-29")
        self.assertIsNone(window("2月5日", None))
        self.assertIsNone(window("上次在河堤", 2025))
        with self.assertRaises(ValueError):
            window("2月30日", 2025)

    def test_retired_episode_needs_update(self):
        decisions = iter(
            [
                {"a": "好", "m": [["夜班", "夜班"]]},
                {"a": "好", "replace": [["M1", "白班", "白班"]]},
            ]
        )
        with ExperienceEngine(
            ":memory:",
            lambda t: np.ones((len(t), 2), dtype=np.float32),
            lambda *_: (next(decisions), {}),
            None,
        ) as engine:
            idx = HybridIndex(engine)
            self.assertEqual(idx.recall("空"), {})
            engine.observe("2025-01-01", "夜班")
            with self.assertRaises(RuntimeError):
                idx.recall("旧索引")
            engine.observe("2025-02-01", "白班")
            idx = HybridIndex(engine)
            self.assertEqual(list(idx.recall("1月排班", 2025, 1)), ["E2"])
            pair = idx.recall("1月排班", 2025, 2)
            self.assertEqual(list(pair), ["E2", "E1"])
            self.assertIn("历史原话", pair["E1"])
            self.assertEqual(idx.recall("3月排班", 2025), {})
            self.assertEqual(idx.recall("1月排班", 2025, 0), {})

    def test_graph_and_keyword(self):
        with ExperienceEngine(
            ":memory:",
            lambda t: np.ones((len(t), 2), dtype=np.float32),
            lambda *_: ({"a": "好", "m": [["雨", "雨"]]}, {}),
            None,
        ) as e:
            e.observe("2025-02-05", "河堤避雨")
            idx = HybridIndex(e)
            paths = idx.paths("河堤")
            self.assertEqual(paths["K"], ["E1"])
            self.assertEqual(paths["G"], ["E1"])
            self.assertEqual(idx.rank(paths), ["E1"])
