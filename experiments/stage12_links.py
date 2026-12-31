"""Model review of candidate predicate links. No future or predicted facts."""

import json
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage12_extract import prefix, request
    from .stage12_vectors import OUT, atoms, load, read
else:
    from stage12_extract import prefix, request
    from stage12_vectors import OUT, atoms, load, read

LIMIT = 0.65
SYSTEM = """只判断两个谓词在各自原话中的语义关系。输出 JSON {"type":"等义或同类或相反或相关或无关或不明","parent":"非空共同概念或空串","reason":"一句依据"}。等义要求核心含义和行为角色一致。同类要求可归纳为具体、可直接复用的共同概念，必须写出短而具体的上位概念。仅同一话题、因果、不同动作、提问当事实、计划与实现、不可靠提取都不能视为等义或同类。否定符号单独保存，对比谓词本身，留意谓词内部否定。比较语义不合并人物。"""
TYPES = {"等义", "同类", "相反", "相关", "无关", "不明"}


def stream():
    data = read(OUT / "cosine.json")
    indices = {x: i for i, x in enumerate(data["terms"])}
    past = []
    for n, row in enumerate(load(), 1):
        current = []
        for part in ("prefix", "full"):
            text = prefix(row["text"]) if part == "prefix" else row["text"]
            nodes = []
            for i, (who, k, v, sign, q) in enumerate(atoms(row, part)):
                if part == "prefix" and k != "C":
                    continue
                node = {
                    "id": f"{n}{part[0]}{i}",
                    "day": n,
                    "who": who,
                    "kind": k,
                    "term": v,
                    "sign": sign,
                    "quote": q,
                    "text": text,
                }
                nodes.append(node)
                scores = data["cosine"][indices[v]]
                targets = sorted(
                    [
                        y
                        for y in past
                        if k == y["kind"]
                        and y["term"] != v
                        and scores[indices[y["term"]]] >= LIMIT
                    ],
                    key=lambda y: -scores[indices[y["term"]]],
                )[:2]
                for y in targets:
                    yield "candidate", (y, node, scores[indices[y["term"]]])
            if part == "full":
                current = nodes
            yield part, nodes
        past.extend(current)


def persist(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    temp.replace(path)


def review(call, old, new):
    for _ in range(3):
        result = call(SYSTEM, {"旧": old, "新": new})
        x = result["response"]
        if (
            x.get("type") in TYPES
            and isinstance(x.get("parent"), str)
            and (x["type"] != "同类" or x["parent"].strip())
        ):
            return result
    raise ValueError("bad review")


def run(client, model):
    path = OUT / "links.json"
    links = read(path) if path.exists() else {}

    def call(system, payload):
        return request(client, model, system, payload)

    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {}
        for tag, data in stream():
            if tag != "candidate":
                continue
            old, new, _sim = data
            key = old["id"] + "-" + new["id"]
            if key not in links:
                jobs[key] = pool.submit(review, call, old, new)
        for key, f in jobs.items():
            links[key] = f.result()
            persist(path, links)
    print(len(links))


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
