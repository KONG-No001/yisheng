import unittest

from experiments.stage11_logic import DIALOGUES, GROUPS, QUESTIONS, load, replay
from experiments.stage11_logic_score import rate


class LogicExperimentTests(unittest.TestCase):
    def test_decisions_and_search(self):
        for case in DIALOGUES:
            replay(case)
            for step in load(case):
                calls = step["calls"]
                direct = calls["generate"][-1]["response"]
                self.assertEqual(direct, step["decisions"]["A"])
                self.assertEqual("revise" in calls, bool(step["found"]))
                for g, stages in GROUPS.items():
                    last = next(
                        stage
                        for stage in reversed(stages)
                        if stage in calls and stage != "search"
                    )
                    final = calls[last][-1]
                    self.assertNotIn("error", final)
                    self.assertEqual(
                        step["decisions"][g].get("edges", []),
                        final["response"].get("edges", []),
                    )
                for doc in step["found"].values():
                    self.assertLess(doc["turn"], step["n"])
                    self.assertEqual(doc["quote"], DIALOGUES[case][doc["turn"] - 1])

    def test_coverage(self):
        edges, labels, _ = rate()
        self.assertEqual(set.union(*edges.values()), set(labels))
        rows = load("answers")
        self.assertEqual(len(rows), len(GROUPS) * len(QUESTIONS))
        self.assertEqual(
            {(r["g"], r["i"]) for r in rows},
            {(g, i) for g in GROUPS for i in range(len(QUESTIONS))},
        )
        for r in rows:
            self.assertEqual(QUESTIONS[r["i"]][1], r["q"])
            self.assertGreater(r["ms"], 0)
            self.assertTrue(all(t > 0 for t in r["usage"]))
