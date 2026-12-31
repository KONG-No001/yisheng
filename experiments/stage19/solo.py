"""Single open question without the other interview cues."""

import json
from concurrent.futures import ThreadPoolExecutor

from experiments.settings import make_client

from .interview import HERE, PROMPT, Q, pack, read, record, request, save


def run(arm):
    path = HERE / f"solo_{arm}.json"
    if path.exists():
        return
    ids, hints = pack(arm, read(HERE / "hits.json")[0])
    payload = {"对话": [record(n)[:4] for n in ids], "线索": hints, "问题": {"1": Q[0]}}
    with make_client(max_retries=2) as client:
        out, usage = request(
            client,
            PROMPT.replace("1至10", "1"),
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            True,
        )
    save(path, {"ids": ids, "out": out, "usage": usage})


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run, ["full", "before", "after"]))
