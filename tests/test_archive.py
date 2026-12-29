"""Check archived results offline from a repository checkout."""

import json
import re
import sqlite3
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments"


class ArchiveTest(unittest.TestCase):
    def test_links(self):
        for f in [
            ROOT / "README.md",
            *EXP.rglob("*.md"),
            *(ROOT / "docs").glob("*.md"),
        ]:
            for raw in re.findall(r"\]\(([^)]+)\)", f.read_text("utf-8-sig")):
                if raw.startswith(("https://", "http://", "#")):
                    continue
                dest = (f.parent / raw.split("#", 1)[0]).resolve()
                self.assertTrue(dest.is_relative_to(ROOT) and dest.exists(), (f, raw))

    def test_data(self):
        for f in EXP.rglob("*.json"):
            json.loads(f.read_text("utf-8-sig"))
        for f in (EXP / "stage4-archive").glob("*.zlib"):
            json.loads(zlib.decompress(f.read_bytes()))
        for f in [
            EXP / "events-result.md",
            EXP / "time-report.md",
            EXP / "growth-report.md",
            EXP / "stage4-report.md",
            *(EXP / f"stage{i}/report.md" for i in range(5, 9)),
        ]:
            self.assertTrue(f.is_file())

    def test_annual_snapshot(self):
        db = sqlite3.connect(
            (EXP / "stage8/year.db").as_uri() + "?mode=ro&immutable=1", uri=True
        )
        try:
            self.assertEqual(db.execute("pragma quick_check").fetchone(), ("ok",))
            self.assertEqual(
                db.execute("select count(*),count(distinct day) from runs").fetchone(),
                (1000, 365),
            )
            self.assertEqual(
                db.execute("select count(*) from nodes").fetchone(), (1125,)
            )
            for (trace,) in db.execute("select trace from runs"):
                self.assertIn("delta", json.loads(zlib.decompress(trace)))
        finally:
            db.close()
        scores = json.loads((EXP / "stage8/scores.json").read_text("utf8"))
        self.assertEqual(sum(r["result"] == "正确" for r in scores), 33)
