"""Replay the original month in order. Completed days are checkpoints."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yisheng.pending import PendingGraph

if __package__:
    from .stage11_graph import SYSTEM as WRITER
    from .stage11_single import SYSTEM, request, verdict
else:
    from stage11_graph import SYSTEM as WRITER
    from stage11_single import SYSTEM, request, verdict

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage11" / "month"
TRACE = OUT / "trace.json"
WRITE = (
    WRITER
    + """
这是连续多日的交互。留意跨日规律、可能的例外与后续澄清。在有具体线索但尚不确定时可以提出待检验的候选关系，保留条件，不强行关联。待确认关系不作事实。"""
)
CHECK = SYSTEM.replace(
    "在新命题出现时", "结合截至今天的全部原话，保持两端原命题的时态和范围"
)
ANCHOR = """核验今天新增的原话能否独立解释这条关系从证据不足改为指定判断。只有今天提供实质性的澄清、印证或反证，直接解决原关系的疑点，才摘录今天的连续原文。仅相似、无关、新情况或原本即可判断均返回空串。只输出 JSON {"evidence":"今天的逐字片段或空串","reason":"简短依据"}。不增改关系。"""


def days():
    src = (ROOT / "month.py").read_text(encoding="utf-8-sig")
    return src.split('days = """', 1)[1].split('""".splitlines()', 1)[0].splitlines()


def decision(row):
    status = verdict(row["judge"]["response"])
    if "anchor" in row:
        fragment = row["anchor"]["response"]["evidence"]
        if not fragment.strip():
            return "证据不足", ""
        return status, fragment
    return status, ""


def apply(book, step):
    proposal = step["writer"][-1]["response"]
    _, edges = book.prepare(step["quote"], proposal)
    if edges != [r["edge"] for r in step["reviews"]]:
        raise ValueError("review queue mismatch")
    book.append(step["quote"], proposal, [decision(r) for r in step["reviews"]])


def simulate(book, quote, call, pool):
    view = book.at()
    quotes = book.graph.quotes()
    ctx = {
        "原话": quotes,
        "旧图": {
            **book.graph.compact(edges=False),
            "已通过关系": view["edges"],
            "待确认": view["pending"],
            "已撤销编号": [k for k, m in view["nodes"].items() if "withdrawn" in m],
        },
        "下个编号": f"C{len(view['nodes']) + 1}",
        "本轮原话": quote,
    }
    attempts = []
    for _ in range(3):
        result = call(WRITE, ctx)
        attempts.append(result)
        raw = result["response"]
        try:
            nodes, edges = book.prepare(quote, raw)
            break
        except (TypeError, ValueError) as err:
            ctx["上次输出及校验错误"] = [raw, str(err)]
    else:
        raise ValueError("invalid writer output")
    today = len(quotes) + 1

    def review(edge):
        src, kind, dst = edge
        a, b = nodes[src], nodes[dst]
        payload = {
            "新命题": [a["turn"], a["claim"]],
            "提议关系（新到旧）": kind,
            "旧命题": [b["turn"], b["claim"]],
            "原话": {**quotes, today: quote},
        }
        old = a["turn"] < today
        result = call(CHECK if old else SYSTEM, payload)
        row = {"edge": edge, "judge": result}
        status = verdict(result["response"])
        if old and status != "证据不足":
            row["anchor"] = call(
                ANCHOR, {**payload, "今天轮号": today, "拟改判": status}
            )
        return row

    return {
        "quote": quote,
        "writer": attempts,
        "reviews": list(pool.map(review, edges)),
    }


def run(client, model):
    OUT.mkdir(parents=True, exist_ok=True)
    data = (
        json.loads(TRACE.read_text(encoding="utf8"))
        if TRACE.exists()
        else {"model": model, "steps": []}
    )
    steps = data["steps"]
    texts = days()
    assert (
        len(texts) == 30
        and data["model"] == model
        and [s["quote"] for s in steps] == texts[: len(steps)]
    )
    book = PendingGraph()
    for step in steps:
        apply(book, step)

    def call(prompt, payload):
        return request(client, model, prompt, payload)

    with ThreadPoolExecutor(max_workers=5) as pool:
        for quote in texts[len(steps) :]:
            step = simulate(book, quote, call, pool)
            apply(book, step)
            steps.append(step)
            tmp = TRACE.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
            tmp.replace(TRACE)
            print(len(steps), len(book.history), len(book.at()["pending"]), flush=True)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
