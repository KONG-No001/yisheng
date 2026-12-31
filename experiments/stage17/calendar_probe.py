"""Follow-up limited to the five probes affected by Chinese month parsing."""

import json
import zlib

from .audit import RUNS, save
from .qa import (
    END,
    INPUT,
    MODEL,
    PROMPT,
    IsolatedEngine,
    SubjectIndex,
    probes,
    request,
)
from .score import restore


def contexts():
    logs = json.loads(zlib.decompress(RUNS.read_bytes()))
    with IsolatedEngine(":memory:", None, None, None) as e:
        for m, end in END.items():
            restore(e, logs, end)
            for kind, q, turns, gold in probes(m):
                if kind != "换班":
                    continue
                quotes = SubjectIndex(e).recall(q, year=2025)
                yield {
                    "month": m,
                    "end": end,
                    "turns": turns,
                    "ids": list(quotes),
                    "q": q,
                    "context": "\n".join(quotes.values())[:900],
                }


def run(client, model=MODEL):
    rows = list(contexts())
    for r in rows:
        payload = {
            "回访日": INPUT[r["end"] - 1][0],
            "问题": r["q"],
            "候选记忆": r["context"],
        }
        r["answer"], r["tokens"] = request(
            client, PROMPT, json.dumps(payload, ensure_ascii=False)
        )
        print(r["month"], r["answer"])
    save("calendar.json", rows)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
