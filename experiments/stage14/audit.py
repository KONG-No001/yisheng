"""Offline review of a single, manually graded run."""

import json
from pathlib import Path

from yisheng.experience import ExperienceEngine

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "stage13"


def read(name, folder=HERE):
    return json.loads((folder / (name + ".json")).read_text(encoding="utf8"))


scores = {
    "old": ("第十三阶段", [0, 1, 2, 2, 1, 2, 2, 2, 2, 1]),
    "control": ("原版重跑", [0, 2, 2, 2, 2, 2, 2, 2, 2, 1]),
    "hidden": ("同库隐藏经历", [0, 2, 2, 2, 0, 2, 2, 2, 2, 1]),
    "experience": ("直接召回经历", [0, 2, 1, 2, 0, 2, 2, 2, 2, 1]),
    "timeline": ("经历和时间回查", [2, 2, 2, 2, 2, 2, 2, 2, 2, 1]),
}


def audit():
    inputs = read("input", OLD)
    data = {"old": read("yisheng", OLD)["queries"]}
    for row, qa in zip(data["old"], read("yisheng_qa", OLD), strict=True):
        row["qa"] = qa
    for name in ("control", "experience", "hidden", "timeline"):
        data[name] = read(name)
        store = read(("control" if name == "control" else "experience") + "_store")
        assert len(store["writes"]) == len(inputs["days"]) == 30
        with ExperienceEngine(":memory:", None, None, None) as engine:
            engine.nodes = store["nodes"]
            for m in engine.nodes.values():
                if m.get("kind") == "experience":
                    assert m["text"] == inputs["days"][m["n"] - 1]
                    assert all(engine.nodes[r]["n"] == m["n"] for r in m["refs"])
            for i, r in enumerate(data[name]):
                assert len(r["ids"]) <= 4
                if name == "timeline":
                    assert r["base_ids"] == data["experience"][i]["ids"]
                    quotes = engine.timeline(r["base_ids"])
                    assert list(quotes) == r["ids"]
                    texts = quotes.values()
                else:
                    texts = [engine.nodes[k]["text"] for k in r["ids"]]
                assert r["context"] == "\n".join(texts)[:900]
    lines = [
        "# 第十四阶段逐题对照",
        "",
        "括号中列出实际入选的节点，各库独立编号。前十题每题 2 分，末两题单列。",
        "",
    ]
    for name, (label, s) in scores.items():
        assert [r["q"] for r in data[name]] == inputs["questions"]
        print(label, sum(s), sum(r["qa"]["usage"]["total_tokens"] for r in data[name]))
    for i, q in enumerate(inputs["questions"]):
        lines.extend([f"## Q{i + 1} {q}", ""])
        for name, (label, s) in scores.items():
            r = data[name][i]
            assert r["qa"]["q"] == q
            ids = "、".join(r.get("ids", []))
            grade = f"{s[i]}/2" if i < 10 else "正确拒答"
            lines.extend(
                [
                    f"### {label} · {grade}",
                    "",
                    r["qa"]["answer"],
                    "",
                    "候选记忆" + (f"（{ids}）" if ids else ""),
                    "",
                    "```text",
                    r["context"],
                    "```",
                    "",
                ]
            )
    (HERE / "answers.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    audit()
