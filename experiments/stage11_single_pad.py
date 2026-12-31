"""Post-hoc length control. No additional evidence, no extra changes to the graph."""

from concurrent.futures import ThreadPoolExecutor
from random import Random

if __package__:
    from .stage11_single import SYSTEM, read, request, save, verdict
else:
    from stage11_single import SYSTEM, read, request, save, verdict


def run(client, model):
    models = read("config")["models"]
    assert models["E"] == model
    reviews = read("reviews")
    lengths = {
        (x["group"], x["case"], x["edge"]): x["calls"][0]["usage"][0] for x in reviews
    }
    jobs = [r for r in reviews if r["group"].endswith("1")]
    Random(204).shuffle(jobs)

    def judge(row):
        tag = row["group"][0]
        key = (row["case"], row["edge"])
        gap = lengths[(tag + "3", *key)] - lengths[(tag + "1", *key)]
        payload = {**row["payload"], "占位请忽略": "123" * max(gap - 8, 1)}
        calls = []
        for _ in range(3):
            record = request(client, models[tag], SYSTEM, payload)
            calls.append(record)
            try:
                verdict(record["response"])
                break
            except ValueError:
                record["invalid"] = True
        return {**row, "group": tag + "0", "payload": payload, "calls": calls}

    with ThreadPoolExecutor(max_workers=5) as pool:
        saved = []
        for r in pool.map(judge, jobs):
            saved.append(r)
            save("padding", saved)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
