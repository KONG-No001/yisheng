"""Read-only paired evaluation on the same date and question, without answer leakage."""

import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from experiments.stage15.probes import (
    END,
    PROMPT,
    ExperienceEngine,
    connect,
    prefix,
    questions,
)
from yisheng.hybrid import HybridIndex
from yisheng.subject_index import SubjectIndex

from .year import DB, HERE, INPUT, MODEL, IsolatedEngine, encoder, request


def db17():
    return sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)


def probes(month):
    for spec in questions(month):
        if spec[0].startswith(("当前", "历史")) or spec[0] == "换班":
            yield spec
    if month == 12:
        yield ("无记录", "阿远现在上什么班？按最近一次排班表回答。", [], "未知")
        yield ("未指明", "他现在上什么班？按最近一次排班表回答。", [], "未知")
        yield (
            "两人",
            "小林和小琳最近一次排班表里分别上什么班？",
            [913, 916],
            "小林晚班、小琳早班",
        )


def run(client, model=MODEL):
    assert model == MODEL
    encode = encoder()
    from experiments.stage15.year import DB as prior_db

    if not prior_db.exists():
        import zlib

        from experiments.stage15.audit import ARCHIVE, replay

        logs = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
        nodes = replay(logs, False)[0]
        vectors = dict(
            zip(nodes, encode([m["text"] for m in nodes.values()]), strict=True)
        )

    qs = list(dict.fromkeys(q for m in END for _, q, _, _ in probes(m)))
    cache = {q: encode([q])[0] for q in qs}

    def embed(rows):
        return [cache[q] for q in rows]

    def answer(item):
        row, arm = item
        a = row[arm]
        payload = {
            "回访日": INPUT[row["end"] - 1][0],
            "问题": row["q"],
            "候选记忆": a["context"],
        }
        a["answer"], a["tokens"] = request(
            client, PROMPT, json.dumps(payload, ensure_ascii=False)
        )

    with (
        ExperienceEngine(":memory:", embed, None, None) as old,
        IsolatedEngine(":memory:", embed, None, None) as new,
    ):
        for month, end in END.items():
            file = HERE / f"m{month:02}.json"
            if file.exists():
                continue
            while True:
                with closing(db17()) as db:
                    if db.execute("select count(*) from runs").fetchone()[0] >= end:
                        prefix(db, new, end)
                        break
                time.sleep(10)
            if prior_db.exists():
                with closing(connect()) as db:
                    prefix(db, old, end)
            else:
                old.nodes = replay(logs[:end], False)[0]
                old.vec = {k: vectors[k] for k in old.nodes}
                old.n = end
            indexes = {
                "old": HybridIndex(old),
                "write": HybridIndex(new),
                "both": SubjectIndex(new, chinese_months=False),
            }
            rows = []
            for kind, q, turns, gold in probes(month):
                r = {"kind": kind, "q": q, "turns": turns, "gold": gold, "end": end}
                for arm, idx in indexes.items():
                    quotes = idx.recall(q, year=2025, limit=4)
                    r[arm] = {
                        "ids": list(quotes),
                        "sources": [idx.engine.nodes[k]["n"] for k in quotes],
                        "context": "\n".join(quotes.values())[:900],
                    }
                rows.append(r)
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(answer, [(r, arm) for r in rows for arm in indexes]))
            file.with_suffix(".tmp").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8"
            )
            file.with_suffix(".tmp").replace(file)
            print("month", month, len(rows), flush=True)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
