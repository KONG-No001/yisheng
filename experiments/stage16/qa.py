"""Optional live verification, outputs never written into the year."""

import json
import zlib
from concurrent.futures import ThreadPoolExecutor

from experiments.stage15.probes import MODEL, PROMPT, request

from .run import ARCHIVE, HERE, ExperienceEngine, replay


def inputs():
    with ExperienceEngine(":memory:", None, None, None) as engine:
        engine.nodes = replay(json.loads(zlib.decompress(ARCHIVE.read_bytes())), False)[
            0
        ]
        for name in ("scenes", "annual"):
            for item in json.loads(
                (HERE / (name + ".json")).read_text(encoding="utf8")
            ):
                if name == "annual" and not item["kind"].startswith("历史"):
                    continue
                trial = item["day"] if name == "scenes" else item
                for mode in ["semantic", "hybrid"] if name == "scenes" else ["hybrid"]:
                    ids = trial["hits"][mode]
                    # Already expanded by timeline: render without following a second hop.
                    lines = []
                    for k in ids:
                        m = engine.nodes[k]
                        if m.get("kind") == "experience":
                            label = (
                                "历史原话，部分状态已更新"
                                if any(engine.nodes[r].get("next") for r in m["refs"])
                                else "用户原话"
                            )
                            lines.append(f"{m['day']} {label}：{m['text']}")
                        else:
                            lines.append(m["text"])
                    yield {
                        "q": trial["q"],
                        "mode": mode,
                        "ids": ids,
                        "context": "\n".join(lines)[:900],
                    }


def run(client, model=MODEL):
    assert model == MODEL
    path = HERE / "qa.json"
    outputs = json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    tasks = list(inputs())
    assert all(all(a[k] == v for k, v in t.items()) for a, t in zip(outputs, tasks))

    def ask(t):
        payload = {"回访日": "2025-12-31", "问题": t["q"], "候选记忆": t["context"]}
        text, usage = request(client, PROMPT, json.dumps(payload, ensure_ascii=False))
        return {**t, "answer": text, "usage": usage}

    with ThreadPoolExecutor(max_workers=6) as pool:
        for a in pool.map(ask, tasks[len(outputs) :]):
            outputs.append(a)
            if len(outputs) % 30 == 0 or len(outputs) == len(tasks):
                path.with_suffix(".tmp").write_text(
                    json.dumps(outputs, ensure_ascii=False, indent=1), encoding="utf8"
                )
                path.with_suffix(".tmp").replace(path)
                print(len(outputs), flush=True)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
