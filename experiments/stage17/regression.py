"""Check that non-roster evidence can still be found in the newly written network."""

import json
from contextlib import closing

from experiments.stage15.probes import prefix
from experiments.stage16.run import PREV, vectors

from .audit import save
from .qa import SubjectIndex, db17
from .year import IsolatedEngine


def main():
    with closing(db17()) as db, IsolatedEngine(":memory:", vectors(), None, None) as e:
        prefix(db, e, 1000)
        index = SubjectIndex(e)
        rows = []
        for case in json.loads((PREV / "scenes.json").read_text(encoding="utf8")):
            rows.append(("场景", case["q"], [case["turn"]]))
        for case in json.loads((PREV / "m12.json").read_text(encoding="utf8")):
            if case["kind"] in ("项目", "纪念品"):
                rows.append((case["kind"], case["q"], case["turns"]))
        out = []
        for kind, q, turns in rows:
            ids = list(index.recall(q, 2025))
            out.append(
                {
                    "kind": kind,
                    "q": q,
                    "turns": turns,
                    "ids": ids,
                    "stored": all(f"E{n}" in e.nodes for n in turns),
                    "hit": all(f"E{n}" in ids for n in turns),
                }
            )
        save("regression.json", out)
        for kind in ("场景", "项目", "纪念品"):
            results = [r for r in out if r["kind"] == kind]
            print(
                kind,
                len(results),
                sum(r["stored"] for r in results),
                sum(r["hit"] for r in results),
            )


if __name__ == "__main__":
    main()
