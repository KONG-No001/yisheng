"""Replay the frozen user stream serially. Do not feed reference answers to the engine."""

import json
from pathlib import Path

from experiments.stage15.year import INPUT, MODEL, encoder, library, request
from yisheng.isolated import IsolatedEngine

HERE = Path(__file__).resolve().parent
DB = HERE / "year.db"


def run(client, model=MODEL):
    assert model == MODEL and len(INPUT) == 1000
    encode = encoder()

    def generate(prompt, ctx):
        return request(client, prompt, json.dumps(ctx, ensure_ascii=False), True)

    retries = 0
    while True:
        with IsolatedEngine(DB, encode, generate, library) as e:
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


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
