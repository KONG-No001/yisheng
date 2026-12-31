"""Paired test of active evidence retrieval and independent relation checks."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from time import perf_counter

from yisheng.cognition_graph import CognitiveGraph

if __package__:
    from .stage11_graph import DIALOGUES, SYSTEM, ask
    from .stage11_graph import OUT as NETWORK
    from .stage11_graph_qa import QUESTIONS, context
    from .stage11_graph_qa import SYSTEM as QA
else:
    from stage11_graph import DIALOGUES, SYSTEM, ask
    from stage11_graph import OUT as NETWORK
    from stage11_graph_qa import QUESTIONS, context
    from stage11_graph_qa import SYSTEM as QA

OUT = NETWORK.parent / "logic"
GROUPS = {
    "A": ("generate",),
    "B": ("generate", "review"),
    "C": ("generate", "search", "revise"),
    "D": ("generate", "search", "revise", "recheck"),
}
SELECT = """你是主动寻找反例的检索员。当前只有命题索引和本轮输入。选择最可能挑战本轮候选解释、指向相反情况或不同适用条件的旧节点，工具将查找其原始记忆。只返回JSON {"find":["旧编号"],"target":"要检验的简短命题"}，最多三个不同旧编号。没有可查的反例可返回空数组，不虚构。"""
RULES = """只返回JSON {"edges":[["新节点ID","关系","旧节点ID"]]}，输出本轮应保留的完整边集，可删改或补漏，不修改节点。支持=提供印证；反驳=存在相反证据；补充=具体相关的新信息；限定=适用范围被缩小；撤销=明确纠正作废。允许空数组。每条边方向从本轮新节点指向旧节点。"""
REVISE = (
    """你刚主动调取了反例原文。使用工具返回的真实片段重新考虑本轮关系。只在反例或限制有依据时修订，反例也可能并不成立。"""
    + RULES
)
REVIEW = (
    """你是独立逻辑审查员。对照原话检查每条候选关系及遗漏。逐条核对主体、断言、时态、条件、范围和证据强度。相似或共现本身不证明支持，不同情境可以并存，区分转述、猜测和已确定事实，区分反驳和撤销。保留有充分依据的边。"""
    + RULES
)


def write(name, data):
    path = OUT / (name + ".json")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def load(name):
    return json.loads((OUT / (name + ".json")).read_text(encoding="utf8"))


def request(client, model, system, payload):
    start = perf_counter()
    result, usage = ask(client, model, system, payload)
    return {
        "response": result,
        "usage": usage,
        "ms": round(1000 * (perf_counter() - start)),
    }


def retrieve(book, ids):
    if (
        not isinstance(ids, list)
        or len(ids) > 3
        or not all(isinstance(k, str) for k in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("expected at most three distinct old IDs")
    nodes = book.at()["nodes"]
    if not all(k in nodes for k in ids):
        raise ValueError("unknown old node")
    return {
        k: {"turn": nodes[k]["turn"], "quote": book.quotes()[nodes[k]["turn"]]}
        for k in ids
    }


def dialogue(client, model, case):
    books = {g: CognitiveGraph() for g in GROUPS}
    steps = []
    for n, quote in enumerate(DIALOGUES[case], 1):
        a = books["A"]
        calls = {}

        def step(
            name, system, payload, previous=None, *, calls=calls, a=a, quote=quote
        ):
            attempts = calls[name] = []
            for _ in range(3):
                record = request(client, model, system, payload)
                attempts.append(record)
                result = record["response"]
                try:
                    if name == "search":
                        return retrieve(a, result["find"])
                    if name == "generate":
                        candidate = result
                    else:
                        candidate = {
                            "nodes": previous.get("nodes", []),
                            "edges": result["edges"],
                        }
                    deepcopy(a).append(quote, candidate)
                    return candidate
                except (KeyError, ValueError, TypeError) as err:
                    record["error"] = str(err)
                    payload = {**payload, "结构错误": [result, str(err)]}
            raise RuntimeError((case, name, attempts))

        generate = {
            "原话": a.quotes(),
            "旧图": a.compact(),
            "下个编号": "C" + str(len(a.at()["nodes"]) + 1),
            "本轮原话": quote,
        }
        direct = step("generate", SYSTEM, generate)
        variants = dict.fromkeys(GROUPS, direct)
        evidence = {}
        if direct.get("nodes") and a.at()["nodes"]:
            common = {
                "旧节点": a.compact(edges=False),
                "本轮原话": quote,
                "提议": direct,
            }
            audit = {**common, "历史原话": a.quotes()}
            variants["B"] = step("review", REVIEW, audit, direct)
            evidence = step("search", SELECT, common)
            if evidence:
                variants["C"] = step(
                    "revise",
                    REVISE,
                    {
                        **common,
                        "检索目标": calls["search"][-1]["response"].get("target"),
                        "检索结果": evidence,
                    },
                    direct,
                )
            variants["D"] = step(
                "recheck", REVIEW, {**audit, "提议": variants["C"]}, variants["C"]
            )
        for g, book in books.items():
            book.append(quote, variants[g])
        steps.append(
            {
                "n": n,
                "quote": quote,
                "calls": calls,
                "found": evidence,
                "decisions": variants,
            }
        )
        write(case, steps)
    print(case, {g: len(book.at()["edges"]) for g, book in books.items()}, flush=True)


def replay(case):
    steps = load(case)
    assert [s["quote"] for s in steps] == DIALOGUES[case]
    books = {g: CognitiveGraph() for g in GROUPS}
    for n, s in enumerate(steps, 1):
        assert n == s["n"]
        if "search" in s["calls"]:
            ids = s["calls"]["search"][-1]["response"]["find"]
            assert s["found"] == retrieve(books["A"], ids)
        for g, b in books.items():
            decision = s["decisions"][g]
            assert decision.get("nodes") == s["decisions"]["A"].get("nodes")
            b.append(s["quote"], decision)
    return books


def probe_all(client, model):
    books = {k: replay(k) for k in DIALOGUES}

    def probe(pair):
        i, g = pair
        case, q, opts, _, _ = QUESTIONS[i]
        ctx = context("alpha_asof", case, q, {case: books[case][g]}, None)
        record = request(client, model, QA, {**ctx, "问题": q, "选项": opts + "/未知"})
        return {"i": i, "g": g, "q": q, **record}

    with ThreadPoolExecutor(max_workers=4) as pool:
        write(
            "answers",
            list(
                pool.map(probe, [(i, g) for i in range(len(QUESTIONS)) for g in GROUPS])
            ),
        )


def run(client, model):
    OUT.mkdir(parents=True, exist_ok=True)
    write(
        "config",
        {
            "model": model,
            "generate": SYSTEM,
            "review": REVIEW,
            "search": SELECT,
            "revise": REVISE,
            "qa": QA,
        },
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda case: dialogue(client, model, case), DIALOGUES))
    probe_all(client, model)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
