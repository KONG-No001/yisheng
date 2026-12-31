"""Matched read-only comparisons. The writer never sees questions or reference keys."""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from yisheng.cognition_graph import CognitiveGraph

if __package__:
    from .stage11_graph import DIALOGUES, OUT, ask
    from .stage11_qa import MODES as BASE
    from .stage11_qa import QUESTIONS, SYSTEM, snapshots
else:
    from stage11_graph import DIALOGUES, OUT, ask
    from stage11_qa import MODES as BASE
    from stage11_qa import QUESTIONS, SYSTEM, snapshots

MODES = {
    **BASE,
    "nodes": "只给节点",
    "edges": "节点和关系",
    "asof": "按提问时间截取网络",
    "alpha_nodes": "字母节点",
    "alpha_edges": "字母网络",
    "alpha_asof": "字母网络按时间截取",
}


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def graphs():
    result = {}
    for case, texts in DIALOGUES.items():
        archive = load(OUT / (case + ".json"))
        assert [x["quote"] for x in archive["steps"]] == texts
        book = CognitiveGraph()
        for row in archive["steps"]:
            book.append(row["quote"], row["decision"])
        assert book.at() == archive["graph"]
        result[case] = book
    return result


def context(mode, case, q, books, views):
    if mode in BASE:
        keys = ["原话", "最新认知"] if mode == "both" else [BASE[mode]]
        return {k: views[case][k] for k in keys}
    letters = mode.startswith("alpha_")
    mode = mode.removeprefix("alpha_")
    match = re.search(r"第([0-9]+)轮", q)
    cutoff = int(match[1]) if match and mode == "asof" else None
    return books[case].compact(cutoff, edges=mode != "nodes", letters=letters)


def run(client, model, extend=False):
    books = graphs()
    views = snapshots()
    assert model == load(OUT / "config.json")["model"]

    def probe(job):
        i, mode = job
        case, q, opts, _, _ = QUESTIONS[i]
        ctx = context(mode, case, q, books, views)
        resp, usage = ask(
            client, model, SYSTEM, {**ctx, "问题": q, "选项": opts + "/未知"}
        )
        return {"i": i, "mode": mode, "q": q, "answer": resp, "usage": usage}

    jobs = [
        (i, m)
        for i in range(len(QUESTIONS))
        for m in MODES
        if (not extend or m.startswith("alpha_"))
        and (not m.endswith("asof") or "第" in QUESTIONS[i][1])
    ]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(probe, jobs))
    # Same payload without a time expression: pair identical answers instead of introducing sampling noise.
    for r in rows.copy():
        if r["mode"].endswith("edges") and "第" not in r["q"]:
            rows.append(
                {**r, "mode": r["mode"].replace("edges", "asof"), "reused": r["mode"]}
            )
    if extend:
        previous = load(OUT / "answers.json")
        assert previous["model"] == model and previous["system"] == SYSTEM
        rows.extend(
            r for r in previous["results"] if not r["mode"].startswith("alpha_")
        )
    (OUT / "answers.json").write_text(
        json.dumps(
            {"model": model, "system": SYSTEM, "results": rows},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
