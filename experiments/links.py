"""用原始事件的引用关系展开一跳，保持原相似度排序。"""


def expand(ranking, memories):
    hits = set(list(ranking)[:3])
    linked = {}
    for memory in memories:
        sources = {r["id"] for r in memory["evidence"]}
        if memory["id"] not in hits and sources <= hits:
            linked[memory["id"]] = sorted(sources)
    return linked
