"""Freeze the input, evidence and retrieval budgets without requiring live credentials."""

import json
import unittest
import zlib

from experiments.stage15.audit import ARCHIVE, HERE, INPUT, MODES, inspect_edges, replay
from experiments.stage15.scenes import cases
from experiments.stage15.score import LABELS


class AnnualExperienceTest(unittest.TestCase):
    def test_committed_prefixes(self):
        rows = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
        self.assertEqual(len(rows), 1000)
        self.assertEqual(len({day for day, _ in INPUT}), 365)
        nodes, _, growth, probes = replay(rows)
        audit = json.loads((HERE / "audit.json").read_text(encoding="utf8"))
        self.assertEqual(growth, audit["growth"])
        self.assertEqual(
            inspect_edges(nodes), (audit["shifts"], audit["mismatched_names"])
        )
        self.assertEqual(len(probes), 126)
        grades = json.loads((HERE / "grades.json").read_text(encoding="utf8"))
        for month, labels in grades.items():
            batch = [r for r in probes if r["month"] == int(month)]
            self.assertEqual(len(labels), len(MODES))
            for string in labels:
                self.assertEqual(len(string), len(batch))
                self.assertTrue(set(string) <= LABELS.keys())

    def test_scene_provenance(self):
        samples = json.loads((HERE / "scenes.json").read_text(encoding="utf8"))
        self.assertEqual(len(samples), 230)
        for r, spec in zip(samples, cases(), strict=True):
            self.assertEqual({k: r[k] for k in spec}, spec)
            self.assertNotIn(r["smell"], r["q"])
            self.assertNotIn(r["what"], r["q"])
            for mode in MODES:
                a = r[mode]
                self.assertLessEqual(len(a["ids"]), 4)
                self.assertEqual(f"E{r['turn']}" in a["ids"], a["episode"])
