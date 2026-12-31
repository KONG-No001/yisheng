"""Shared 30 days, 12 post-month queries, bounded memory and a common answerer."""

import json
import os
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from experiments.stage11_month import days

WORK = ROOT / "local" / "p13"
MODEL = "deepseek-v4-flash"
Q = [
    "我当初决定不去深圳时，在哪里，闻到了什么？",
    "到月底家里知道我想留下了吗？我说出来之后感觉怎样？",
    "小林之前上什么班，后来换成什么班？",
    "我和小林谁提出想去深圳试试？另一个人答应了吗？",
    "前两次去北湖拍鸟分别栽在哪儿？按先后说。",
    "后来我拍到了什么鸟？那次出门前做了哪两件准备？",
    "我澄清过改方案时烦的原因，究竟是什么？我排除了什么解释？",
    "薄荷叶子发黄时土壤怎样，我决定怎么处理？",
    "这个月我有没有累得不行却还主动让你帮忙的例子？要你帮什么？",
    "我什么时候只想让你听，什么时候想让你直接帮忙？各举一个具体工作场景。",
    "我决定留下的那天穿的外套是什么颜色？",
    "我买的二手镜头具体是什么品牌？",
]


def access(tag):
    port, key = json.loads((WORK / "gateway").read_text())
    return f"http://127.0.0.1:{port}/{tag}/v1", key


def post(tag, path, payload):
    url, key = access(tag)
    req = urllib.request.Request(
        url + path,
        json.dumps(payload, ensure_ascii=False).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    return json.load(urllib.request.urlopen(req, timeout=180))


def chat(tag, system, text, structured=False):
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ],
    }
    if structured:
        payload["response_format"] = {"type": "json_object"}
    r = post(tag, "/chat/completions", payload)
    text = r["choices"][0]["message"]["content"]
    return (json.loads(text) if structured else text), r["usage"]


def stamp(i):
    return date(2025, 1, i).isoformat()


def save(name, d):
    f = HERE / (name + ".json")
    tmp = f.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(d, ensure_ascii=False, indent=2, default=str), encoding="utf8"
    )
    tmp.replace(f)


def new(name):
    return {
        "name": name,
        "model": MODEL,
        "started": time.time(),
        "writes": [],
        "queries": [],
    }


def write(d, i, value, t):
    d["writes"].append(
        {"day": i, "result": value, "seconds": round(time.perf_counter() - t, 3)}
    )
    save(d["name"], d)
    print(i, flush=True)


def recall(d, q, memories, t):
    d["queries"].append(
        {
            "q": q,
            "context": "\n".join(memories[:4])[:900],
            "seconds": round(time.perf_counter() - t, 3),
        }
    )
    d["finished"] = time.time()
    save(d["name"], d)


def yisheng():
    import numpy as np

    from yisheng.engine import Engine

    def encode(texts):
        return np.array(
            [
                a["embedding"]
                for a in post("yisheng", "/embeddings", {"input": list(texts)})["data"]
            ],
            dtype=np.float32,
        )

    def generate(policy, ctx):
        return chat("yisheng", policy, json.dumps(ctx, ensure_ascii=False), True)

    d = new("yisheng")
    with Engine(":memory:", encode, generate, lambda _: []) as engine:
        for i, text in enumerate(days(), 1):
            t = time.perf_counter()
            engine.observe(stamp(i), text)
            write(d, i, [m["text"] for m in engine.nodes.values() if m["n"] == i], t)
        for q in Q:
            t = time.perf_counter()
            recall(d, q, [engine.nodes[k]["text"] for k in engine.recall(q, 4)], t)


def mem():
    os.environ.update(MEM0_DIR=str(WORK / "mem0"), MEM0_TELEMETRY="false")
    from mem0 import Memory

    url, key = access("mem0")

    def cfg(model, **kw):
        return {
            "provider": "openai",
            "config": {"api_key": key, "openai_base_url": url, "model": model, **kw},
        }

    db = Memory.from_config(
        {
            "llm": cfg(MODEL, temperature=0),
            "embedder": cfg("bge-small-zh", embedding_dims=512),
            "vector_store": {
                "provider": "qdrant",
                "config": {
                    "path": str(WORK / f"q{time.time_ns()}"),
                    "embedding_model_dims": 512,
                },
            },
            "history_db_path": str(WORK / f"m{time.time_ns()}.db"),
        }
    )
    d = new("mem0")
    for i, text in enumerate(days(), 1):
        t = time.perf_counter()
        r = db.add(
            [{"role": "user", "content": text}],
            user_id="test13",
            metadata={"date": stamp(i)},
        )
        write(d, i, r.get("results", []), t)
    for q in Q:
        t = time.perf_counter()
        recall(
            d,
            q,
            [
                x["memory"]
                for x in db.search(q, top_k=4, filters={"user_id": "test13"})["results"]
            ],
            t,
        )


if __name__ == "__main__":
    {"mem0": mem, "yisheng": yisheng}[sys.argv[1]]()
