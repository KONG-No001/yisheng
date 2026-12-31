"""Run from the repository root with python -m experiments.stage14.run."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from experiments.stage13 import bench as b
from yisheng.engine import Engine
from yisheng.experience import ExperienceEngine

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(b.HERE))
from experiments.stage13.answer import ask


def save(name, data):
    (HERE / (name + ".json")).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )


def run(name):
    usage = []

    def encode(texts):
        rows = b.post(name, "/embeddings", {"input": list(texts)})["data"]
        return np.array([x["embedding"] for x in rows], dtype=np.float32)

    def generate(policy, ctx):
        result, cost = b.chat(name, policy, json.dumps(ctx, ensure_ascii=False), True)
        usage.append(cost)
        return result, cost

    assert json.loads((b.HERE / "input.json").read_text(encoding="utf8")) == {
        "days": b.days(),
        "questions": b.Q,
    }
    cls = {"control": Engine, "experience": ExperienceEngine}[name]
    with cls(":memory:", encode, generate, lambda _: []) as engine:
        writes = []
        for i, text in enumerate(b.days(), 1):
            t = time.perf_counter()
            engine.observe(b.stamp(i), text)
            writes.append(round(time.perf_counter() - t, 4))
            print(name, i, flush=True)
        save(name + "_store", {"writes": writes, "usage": usage, "nodes": engine.nodes})
        for mode in [name, "hidden"] if name == "experience" else [name]:
            rows = []
            for q in b.Q:
                t = time.perf_counter()
                ids = engine.recall(
                    q, 4, **({"experiences": False} if mode == "hidden" else {})
                )
                ctx = "\n".join(engine.nodes[k]["text"] for k in ids)[:900]
                rows.append(
                    {
                        "q": q,
                        "ids": ids,
                        "context": ctx,
                        "seconds": time.perf_counter() - t,
                    }
                )
            with ThreadPoolExecutor(max_workers=4) as pool:
                for row, answer in zip(
                    rows, pool.map(ask, [(mode, r) for r in rows]), strict=True
                ):
                    row["qa"] = answer
            save(mode, rows)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        run(name)
