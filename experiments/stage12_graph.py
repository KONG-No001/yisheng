"""Temporal graph joins. Analogy and retrieval never become raw observations."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

if __package__:
    from .stage12_links import OUT, persist, read, request, stream
else:
    from stage12_links import OUT, persist, read, request, stream

REVERSE = """两天存在共同的邻接概念，可能意味着另一端存在共同上位概念，也可能只是偶然共现。只读两天原话，不要发明事实。针对待比较的两端，判断能否提出具体、有区分度的共同场景或功能；仅有笼统的负面状态、主题相关或共现不够。不得认定同义、因果或长期偏好。角色不同、仅为问句或原文不支持则拒绝。只返回 JSON {"parent":"待比较两端的共同概念，不成立则空串","reason":"一句理由"}。"""


def eligible(a, b):
    return a["who"] == b["who"] and a["sign"] == b["sign"] and a["kind"] == b["kind"]


def replay(group, links, reverse):
    memory = []
    edges = {}
    candidates = {}
    proposals = {}
    events = []
    predictions = []
    recalls = []
    for tag, x in stream():
        if tag == "candidate":
            a, b, score = x
            candidates[a["id"], b["id"]] = score
            continue
        if not x:
            continue
        day = x[0]["day"]
        matches = []
        for b in x:
            for a in memory:
                if not eligible(a, b):
                    continue
                pair = (a["id"], b["id"])
                if a["term"] == b["term"]:
                    why = "精确"
                elif pair in candidates and group != "A":
                    why = "向量"
                    if group in ("C", "D"):
                        result = links["-".join(pair)]["response"]
                        if result["type"] not in ("等义", "同类"):
                            continue
                        why = result["type"] + result["parent"]
                else:
                    continue
                matches.append((a, b, why))
        if tag == "prefix":
            for a, b, why in matches:
                for r in memory:
                    if (
                        r["day"] == a["day"]
                        and r["who"] == b["who"]
                        and r["kind"] == "R"
                    ):
                        predictions.append(
                            [
                                day,
                                b["text"],
                                a["day"],
                                r["term"],
                                r["sign"],
                                why,
                                r["id"],
                            ]
                        )
            continue
        contexts = defaultdict(list)
        for a, b, why in matches:
            key = a["id"] + "-" + b["id"]
            edges[key] = why
            if b["kind"] == "C" and b["sign"] == "+":
                contexts[a["day"], b["who"]].append((a["id"], b["id"]))
            if group != "D":
                continue
            # Same response -> propose shared situation, and vice versa.
            for u in memory:
                if (
                    u["day"] != a["day"]
                    or u["who"] != a["who"]
                    or u["kind"] == a["kind"]
                ):
                    continue
                for v in x:
                    if not eligible(u, v) or b["who"] != v["who"]:
                        continue
                    if u["kind"] == "C" and u["sign"] != "+":
                        continue
                    target = u["id"] + "-" + v["id"]
                    if any(
                        (z["id"], w["id"]) == (u["id"], v["id"]) for z, w, _ in matches
                    ):
                        continue
                    proposals.setdefault(
                        target, {"共同邻居": [a, b], "待比较": [u, v], "依据": key}
                    )
        for (prior, who), pairs in contexts.items():
            if any(i != j and k != m for (i, k), (j, m) in combinations(pairs, 2)):
                recalls.append([prior, day, who, pairs])
        if group == "D":
            for key, p in proposals.items():
                if key not in reverse or p["待比较"][1]["day"] != day:
                    continue
                parent = reverse[key]["response"]["parent"].strip()
                if parent:
                    events.append([day, key, parent, p["依据"]])
        memory.extend(x)
    return {
        "edges": edges,
        "proposals": proposals,
        "derived": events,
        "predictions": predictions,
        "recalls": recalls,
    }


def run(client, model):
    path = OUT / "reverse.json"
    results = read(path) if path.exists() else {}
    rows = replay("D", read(OUT / "links.json"), {})["proposals"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {
            k: pool.submit(request, client, model, REVERSE, v)
            for k, v in rows.items()
            if k not in results
        }
        for k, f in jobs.items():
            results[k] = f.result()
            persist(path, results)
    print([(k, r["response"]) for k, r in results.items()])


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
