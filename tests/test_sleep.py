import unittest

from experiments.stage18.audit import build, read_view
from experiments.stage18.sleep import DAY, HERE, NODES, SOURCE, packets, proposal, read


class SleepArchive(unittest.TestCase):
    def test_rounds(self):
        previous = {}
        for i in range(1, 11):
            snapshot = read(HERE / f"night{i}.json")["snapshot"]
            groups = (
                packets()
                if i <= 8
                else [list(range(n, min(n + 80, 1001))) for n in range(1, 1001, 80)]
            )
            self.assertEqual(sorted(n for g in groups for n in g), list(range(1, 1001)))
            self.assertEqual({k: snapshot[k] for k in previous}, previous)
            for k in snapshot.keys() - previous.keys():
                x = snapshot[k]
                self.assertEqual(x["night"], i)
                self.assertTrue(set(x["refs"]) <= set(groups[x["group"]]))
                if x["kind"] in ("link", "idea"):
                    self.assertGreater(len({DAY[n] for n in x["refs"]}), 1)
                    self.assertGreater(len({SOURCE[n] for n in x["refs"]}), 1)
            previous = snapshot
        self.assertEqual(len(previous), 108)
        with self.assertRaises(ValueError):
            proposal("idea", ["x", 1, "S1_0_link"], [1, 2], previous)

    def test_view(self):
        overlay, stats, _ = build()
        self.assertEqual(overlay, read(HERE / "overlay.json"))
        self.assertEqual(stats, read(HERE / "stats.json"))
        view = read_view(overlay)
        self.assertEqual(set(NODES) - set(view), {"M1864", "M1987"})
        self.assertEqual(
            {k for k in view if view[k] != NODES[k]}, set(overlay["summary_reads"])
        )
        self.assertEqual(len(overlay["summary_reads"]), 10)
        self.assertEqual(view["M646"]["text"], SOURCE[NODES["M646"]["n"]])
        self.assertEqual(view["M68"], NODES["M68"])
        self.assertEqual(view["M435"]["status"], "superseded")
        self.assertIn("A806", overlay["reply_warnings"])
        self.assertFalse(view.keys() & overlay["hypotheses"].keys())
        with self.assertRaises(ValueError):
            read_view({**overlay, "archive_sha256": "stale"})
