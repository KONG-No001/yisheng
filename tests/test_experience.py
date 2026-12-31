import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from yisheng.experience import ExperienceEngine


class ExperienceTest(unittest.TestCase):
    def test_history_and_update(self):
        queue = [
            {"a": "好", "m": [["决定留下", "留下"], ["还没说", "没告诉"]]},
            {"a": "好", "replace": [["M2", "已告诉家人", "告诉家人了"]]},
        ]

        def open_db(path):
            return ExperienceEngine(
                path,
                lambda xs: np.ones((len(xs), 1), dtype=np.float32),
                lambda *_: (queue.pop(0), {}),
                lambda _: [],
            )

        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "m.db"
            with open_db(db) as e:
                e.observe("2025-01-01", "车站躲雨，想留下，还没告诉家人")
                self.assertEqual(e.recall("车站"), ["E1"])
                self.assertEqual(e.recall("车站", experiences=False), ["M1", "M2"])
                e.observe("2025-01-02", "告诉家人了")
            with open_db(db) as e:
                hits = e.recall("车站")
                self.assertNotIn("E1", hits)
                self.assertEqual(list(e.timeline(hits, 1)), ["E2"])
                both = e.timeline(hits, 2)
                self.assertEqual(list(both), ["E2", "E1"])
                self.assertIn("历史原话", both["E1"])
                self.assertIn("车站躲雨", both["E1"])
                self.assertEqual(e.timeline(hits, 0), {})

    def test_no_accepted_facts(self):
        with ExperienceEngine(
            ":memory:",
            None,
            lambda *_: ({"a": "好", "m": [["猜测", "没有证据"]]}, {}),
            lambda _: [],
        ) as e:
            e.observe("2025-01-01", "你好")
            self.assertFalse(e.nodes)
