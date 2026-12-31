"""Apply deterministic checks before committing the original scope experiment."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from yisheng.scope_rules import check

if __package__:
    from . import stage11_scope as base
else:
    import stage11_scope as base

OUT = base.OUT.parent / "rules"
TRACE = OUT / "trace.json"


def apply(book, n, s, *, counts=True):
    filtered = deepcopy(s)
    decisions = {}
    for k, r in filtered["reviews"].items():
        a = base.outcome(r, s["text"])
        raw = r["judge"]["response"]
        errors = (
            check(
                book[k],
                n,
                s["text"],
                raw["quote"],
                s["writer"]["response"]["items"],
                raw["action"],
                counts=counts,
            )
            if raw["action"] != "证据不足"
            else []
        )
        if errors:
            raw["action"] = "证据不足"
        decisions[k] = {
            "model": a,
            "errors": errors,
            "final": base.outcome(r, s["text"]),
        }
    base.apply(book, n, filtered)
    return decisions


def run(client, model):
    OUT.mkdir(parents=True, exist_ok=True)
    data = (
        json.loads(TRACE.read_text(encoding="utf8"))
        if TRACE.exists()
        else {"model": model, "steps": [], "counts": True}
    )
    counts = data.get("counts", False)
    steps = data["steps"]
    texts = base.days()
    assert (
        len(texts) == 30
        and data["model"] == model
        and [s["text"] for s in steps] == texts[: len(steps)]
    )
    book = {}
    for n, s in enumerate(steps, 1):
        if apply(book, n, s, counts=counts) != s["decisions"]:
            raise ValueError("checkpoint differs from current rules")

    def call(prompt, payload):
        return base.request(client, model, prompt, payload)

    with ThreadPoolExecutor(max_workers=5) as pool:
        for i in range(len(steps), len(texts)):
            s = base.simulate(pool, call, book, dict(enumerate(texts[:i], 1)), texts[i])
            s["decisions"] = apply(book, i + 1, s, counts=counts)
            steps.append(s)
            tmp = TRACE.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
            tmp.replace(TRACE)
            print(i + 1, len(book), len(s["reviews"]), flush=True)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
