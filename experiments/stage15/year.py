"""Serial replay. Only the user stream and the dated document library are reused."""

import json
import os
import time
from pathlib import Path

import numpy as np

from experiments.stage8 import library
from yisheng.experience import ExperienceEngine

HERE = Path(__file__).resolve().parent
DB = HERE / "year.db"
INPUT = json.loads((HERE.parent / "stage8/inputs.json").read_text(encoding="utf8"))
MODEL = "deepseek-v4-flash"


def encoder():
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(3)
    model = SentenceTransformer(
        str(
            os.getenv("YISHENG_BGE", HERE.parents[2] / "memory-demo" / ".bge-small-zh")
        ),
        device="cpu",
    )

    def encode(texts):
        return model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        ).astype(np.float32)

    return encode


def request(client, system, text, structured=False):
    r = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        max_tokens=4096,
        extra_body={"thinking": {"type": "disabled"}},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ],
        **({"response_format": {"type": "json_object"}} if structured else {}),
    )
    answer = r.choices[0].message.content
    return (json.loads(answer) if structured else answer), [
        r.usage.prompt_tokens,
        r.usage.completion_tokens,
    ]


def run(client, model=MODEL):
    assert model == MODEL and len(INPUT) == 1000
    encode = encoder()

    def generate(prompt, ctx):
        return request(client, prompt, json.dumps(ctx, ensure_ascii=False), True)

    retries = 0
    while True:
        with ExperienceEngine(DB, encode, generate, library) as e:
            assert [
                list(r) for r in e.db.execute("select day,user from runs order by n")
            ] == INPUT[: e.n]
            print("start", e.n, flush=True)
            try:
                for day, user in INPUT[e.n :]:
                    e.observe(day, user)
                    retries = 0
                    if e.n % 25 == 0 or e.n <= 3:
                        print(e.n, day, len(e.nodes), flush=True)
                return
            except (ValueError, TypeError, AttributeError) as exc:
                if retries >= 3:
                    raise
                retries += 1
                print("retry", e.n + 1, type(exc).__name__, flush=True)
                time.sleep(2)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
