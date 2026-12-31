"""Verify frozen inputs, node budgets and source hits; no live calls."""

import json
from collections import Counter

from .qa import inputs
from .run import HERE, PREV, cases, variants

WORDS = ["茶铺", "白鹭", "画画", "汽笛", "橘猫", "拉琴", "双胞胎", "长椅"]


def read(name, base=HERE):
    return json.loads((base / (name + ".json")).read_text(encoding="utf8"))


def main():
    rows = read("scenes")
    old = read("scenes", PREV)
    assert len(rows) == 230
    for row, spec, prev in zip(rows, cases(), old, strict=True):
        assert row["turn"] == spec["turn"] == prev["turn"]
        for mode, q in variants(spec["q"]).items():
            assert row[mode]["q"] == q
            assert all(
                len(ids) == len(set(ids)) <= 4 for ids in row[mode]["hits"].values()
            )
        assert row["day"]["hits"]["semantic"] == prev["timeline"]["ids"]
    counts = {}
    for mode in ("day", "month", "undated"):
        qs = Counter(r[mode]["q"] for r in rows)
        scores = {}
        for name in rows[0][mode]["hits"]:
            positions = []
            for r in rows:
                ids = r[mode]["hits"][name]
                key = "E" + str(r["turn"])
                positions.append(ids.index(key) + 1 if key in ids else 0)
            scores[name] = [positions.count(1), sum(p > 0 for p in positions)]
        counts[mode] = {
            "unique": len(qs),
            "ceiling": sum(min(4, n) for n in qs.values()),
            "top1_top4": scores,
        }
        print(mode, counts[mode])
    annual = read("annual")
    dec = read("m12", PREV)
    for r, a in zip(annual, dec, strict=True):
        assert r["q"] == a["q"] and r["hits"]["semantic"] == a["timeline"]["ids"]
    for group, pool in [
        ("anchors", annual[:8]),
        ("historical", [a for a in annual if a["kind"].startswith("历史")]),
        ("current", [a for a in annual if a["kind"].startswith("当前")]),
        ("projects", [a for a in annual if a["kind"] == "项目"]),
        ("gifts", [a for a in annual if a["kind"] == "纪念品"]),
    ]:
        counts[group] = {
            name: sum(all(f"E{n}" in r["hits"][name] for n in r["turns"]) for r in pool)
            for name in ("semantic", "current_only", "hybrid")
        }
    answers = read("qa")
    assert len(answers) == 482
    for task, a in zip(inputs(), answers, strict=True):
        assert all(a[k] == v for k, v in task.items()) and a["answer"]
    for offset, arm in enumerate(("semantic", "hybrid")):
        scores = Counter()
        for r, a in zip(cases(), answers[offset:460:2], strict=True):
            word = next(x for x in WORDS if x in r["what"])
            gold = r["smell"], word
            present = "E" + str(r["turn"]) in a["ids"]
            ok = all(x in a["answer"] for x in gold)
            scores["both"] += ok
            scores["supported"] += ok and present
            if present and not ok:
                print("inspect", arm, r["turn"], a["answer"])
        counts[arm + "_qa"] = dict(scores)
    counts["shift_terms"] = sum(
        r["gold"] in a["answer"]
        for r, a in zip(
            [r for r in dec if r["kind"].startswith("历史")], answers[460:], strict=True
        )
    )
    counts["qa_tokens"] = sum(sum(a["usage"]) for a in answers)
    print(
        counts["semantic_qa"],
        counts["hybrid_qa"],
        counts["shift_terms"],
        counts["qa_tokens"],
    )
    (HERE / "summary.json").write_text(
        json.dumps(counts, ensure_ascii=False, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    main()
