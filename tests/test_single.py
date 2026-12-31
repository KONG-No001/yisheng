import unittest

from experiments.stage11_single import VERDICTS, candidates, read, verdict
from experiments.stage11_single_score import MAIN, audit


class SingleEdgeTest(unittest.TestCase):
    def test_strict_output(self):
        for label in VERDICTS:
            self.assertEqual(verdict({"verdict": label}), label)
        for bad in [{"verdict": "成立", "edges": []}, {"verdict": "补充"}, None, {}]:
            with self.assertRaises(ValueError):
                verdict(bad)

    def test_evidence_scope(self):
        for _, _, payload in candidates():
            short = payload["E1"]
            self.assertNotIn("原话", short)
            a, b = short["旧命题"][0], short["新命题"][0]
            self.assertEqual(set(map(int, payload["E2"]["原话"])), {a, b})
            self.assertEqual(set(map(int, payload["E3"]["原话"])), set(range(1, b + 1)))

    def test_only_accepted_original_edges(self):
        selected, _, decisions, _ = audit()
        for g in MAIN:
            self.assertEqual(
                selected[g], {k for k in selected["A"] if decisions[g, k] == "成立"}
            )
        self.assertEqual(
            {(a["g"], a["i"]) for a in read("answers")},
            {(g, i) for g in MAIN for i in range(16)},
        )
