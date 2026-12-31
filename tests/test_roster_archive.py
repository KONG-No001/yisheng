"""Offline checks for source isolation and read-only checkpoints."""

import json
import unittest
import zlib

from experiments.stage17.audit import ARCHIVE, HERE, RUNS, bindings, inspect
from experiments.stage17.calendar_probe import contexts
from experiments.stage17.challenge import challenge
from experiments.stage17.score import check


def read(name):
    return json.loads((HERE / (name + ".json")).read_text(encoding="utf8"))


class RosterArchiveTest(unittest.TestCase):
    def test_independent_replay(self):
        self.assertEqual(challenge(), read("challenge"))
        rows = json.loads(zlib.decompress(RUNS.read_bytes()))
        self.assertEqual(len(rows), 1000)
        self.assertEqual(inspect(rows), read("audit")["after"])
        self.assertEqual(bindings(rows)["chain"], read("audit")["chain"])
        self.assertEqual(len(bindings(rows)["chain"]), 24)

    def test_read_sources(self):
        new = json.loads(zlib.decompress(RUNS.read_bytes()))
        old = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
        _, stats = check(new, old)
        self.assertEqual(stats, read("score"))
        for key in ("当前", "历史", "换班"):
            self.assertEqual(stats["both"][key + "含另一人"], 0)
        for task, r in zip(contexts(), read("calendar"), strict=True):
            self.assertTrue(all(r[k] == v for k, v in task.items()))
            self.assertTrue(r["answer"])
        self.assertEqual(len(read("regression")), 252)
