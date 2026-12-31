"""Paired correction test at month-end and year-end, with the same wording."""

import json
import time
from contextlib import closing

from .probes import (
    END,
    HERE,
    INPUT,
    MODEL,
    ExperienceEngine,
    assess,
    connect,
    encoder,
    prefix,
    questions,
)


def run(client, model=MODEL):
    assert model == MODEL
    path = HERE / "early.json"
    rows = json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    with ExperienceEngine(":memory:", encoder(), None, None) as engine:
        for kind, q, turns, gold in questions(12):
            if kind != "项目":
                continue
            m = int(INPUT[turns[0] - 1][0][5:7])
            if m == 12 or any(r["month"] == m for r in rows):
                continue
            while True:
                with closing(connect()) as db:
                    if db.execute("select count(*) from runs").fetchone()[0] >= END[m]:
                        prefix(db, engine, END[m])
                        break
                time.sleep(10)
            hits = engine.recall(q, 4)
            row = {
                "month": m,
                "end": engine.n,
                "kind": kind,
                "q": q,
                "turns": turns,
                "gold": gold,
            }
            for mode, quotes in [
                ("direct", {k: engine.nodes[k]["text"] for k in hits}),
                ("timeline", engine.timeline(hits)),
            ]:
                row[mode] = {
                    "ids": list(quotes),
                    "sources": [engine.nodes[k]["n"] for k in quotes],
                    "context": "\n".join(quotes.values())[:900],
                }
            assess(client, [row])
            rows.append(row)
            path.with_suffix(".tmp").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8"
            )
            path.with_suffix(".tmp").replace(path)
            print(m, flush=True)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
