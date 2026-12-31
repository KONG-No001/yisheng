"""Rehydrate a frozen year in a disposable DB and check the packaged read APIs."""

import json
import tempfile
import zlib
from pathlib import Path

from examples.hello_world import encode
from experiments.stage17.audit import RUNS, replay
from yisheng import MemoryEngine


def check():
    rows = json.loads(zlib.decompress(RUNS.read_bytes()))
    nodes, data, *_ = replay(rows, False)
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "year.db"
        with MemoryEngine(db, encode, None) as e, e.db:
            e.db.executemany(
                "insert into runs values(?,?,?,?,?)",
                [
                    (
                        i,
                        t["context"]["today"],
                        t["context"]["user"],
                        a,
                        zlib.compress(json.dumps(t).encode()),
                    )
                    for i, (a, t) in enumerate(rows, 1)
                ],
            )
            e.db.executemany(
                "insert into nodes values(?,?,?)",
                [
                    (k, json.dumps(m), v.tobytes())
                    for (k, m), v in zip(
                        nodes.items(),
                        encode([m["text"] for m in nodes.values()]),
                        strict=True,
                    )
                ],
            )
            e.db.executemany(
                "insert into data values(?,?)",
                [(k, json.dumps(m)) for k, m in data.items()],
            )
        with MemoryEngine(db, encode, None) as e:
            assert len(rows) == e.n == 1000 and e.nodes == nodes
            for name, value in [("小林", "晚班"), ("小琳", "早班")]:
                hits = e.context("2025-12-31", name + "最近上什么班")["quotes"]
                assert len(hits) == 1 and value in next(iter(hits.values()))
            assert not e.recall("他上什么班")
            sample = e.profile("2025-12-31", "我是怎样的人")["quotes"]
            assert len(sample) == 12 and 1 in sample and 1000 in sample
            assert not any(c["state"] == "已验证" for c in e.claims().values())
            return {
                "turns": e.n,
                "nodes": len(nodes),
                "claims": len(e.claims()),
                "sample": list(sample),
            }


if __name__ == "__main__":
    print(check())
