"""Post-hoc diagnostic, never modifies the archived graph or primary comparison."""

import json
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage11_graph_qa import OUT, QUESTIONS, SYSTEM, ask, graphs
else:
    from stage11_graph_qa import OUT, QUESTIONS, SYSTEM, ask, graphs


def run(client, model):
    case, q, opts, _, _ = QUESTIONS[15]
    book = graphs()[case]
    index = book.compact(letters=True)
    key = "关系（新→旧，撤销保留历史）"
    latest = max(m["原话轮号"] for m in index["认知节点"].values())
    remove = [
        e
        for e in index[key]
        if index["认知节点"][e[0]]["原话轮号"] == latest and e[1] == "支持"
    ]

    def probe(trim):
        ctx = {**index, "问题": q, "选项": opts + "/未知"}
        if trim:
            ctx[key] = [e for e in index[key] if e not in remove]
        resp, usage = ask(client, model, SYSTEM, ctx)
        return {"trim": trim, "answer": resp, "usage": usage}

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(probe, [False, True] * 5))
    print(remove, [r["answer"] for r in rows])
    (OUT / "diagnostic.json").write_text(
        json.dumps(
            {"model": model, "q": q, "removed": remove, "rows": rows},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
