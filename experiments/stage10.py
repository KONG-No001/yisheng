"""Offline paired replay of accepted stage 8 replacements. No model calls."""

import json
import sqlite3
from pathlib import Path

import numpy as np

from yisheng import ChineseSubjects, SubjectEngine, WindowedEngine

ROOT = Path(__file__).resolve().parent
# Manually reviewed labels for these archived pairs, never passed to the engine.
CROSS = {
    "M50",
    "M51",
    "M52",
    "M112",
    "M134",
    "M138",
    "M233",
    "M234",
    "M238",
    "M239",
    "M240",
    "M325",
    "M1025",
}
UNCLEAR = {"M10"}
ROSTER = ["小琳", "小林", "小陈", "小周", "小洲", "老陈", "阿杰", "阿远", "林姐"]


def encode(texts):
    # We test write invariants. The old target is already visible.
    return np.ones((len(texts), 1), dtype=np.float32)


def replay(cls, old, new, user, *, names=ROSTER):
    kwargs = {"identify": ChineseSubjects(names)} if cls is SubjectEngine else {}
    with cls(":memory:", encode, None, None, **kwargs) as net:
        net.nodes["M1"] = dict(old, status="active")
        net.nodes["M1"].pop("next", None)
        net.vec["M1"] = encode([""])[0]
        net.n = new["n"] - 1
        delta = net.consolidate(
            {"replace": [["M1", new["text"], new["evidence"]]]},
            new["day"],
            user,
            {"M1"},
            {},
            {},
        )
        assert not delta["errors"] and "M2" in net.nodes
        return {
            "replaced": net.nodes["M1"]["status"] == "superseded",
            "stored": net.nodes["M2"]["text"],
            "checks": delta.get("subject_checks", []),
        }


def main():
    db = sqlite3.connect(
        (ROOT / "stage8/year.db").as_uri() + "?immutable=1&mode=ro", uri=True
    )
    try:
        nodes = {
            k: json.loads(s)
            for k, s in db.execute("SELECT id,body FROM nodes ORDER BY rowid")
        }
        users = dict(db.execute("SELECT n,user FROM runs"))
    finally:
        db.close()
    rows = []
    for k, new in nodes.items():
        if "prev" not in new:
            continue
        old = nodes[new["prev"]]
        label = "跨主体" if k in CROSS else "不确定" if k in UNCLEAR else "同主体同属性"
        rows.append(
            {
                "id": k,
                "turn": new["n"],
                "label": label,
                "old": old["evidence"],
                "new": new["evidence"],
                "before": replay(WindowedEngine, old, new, users[new["n"]]),
                "after": replay(SubjectEngine, old, new, users[new["n"]]),
            }
        )
    assert len(rows) == 80 and CROSS | UNCLEAR <= {r["id"] for r in rows}
    questions = json.loads((ROOT / "stage9/queries.json").read_text(encoding="utf8"))
    audit = []
    with SubjectEngine(
        ":memory:", encode, None, None, identify=ChineseSubjects(ROSTER)
    ) as net:
        net.nodes = nodes
        for q in questions:
            if "排班表" not in q["question"]:
                continue
            k = q["candidates"][0]
            person = next(n for n in ("小林", "小琳") if n in q["question"])
            before = nodes[k]["text"]
            after = net._history([k])[k]["text"]
            audit.append(
                {
                    "question": q["question"],
                    "id": k,
                    "expected": person,
                    "evidence": nodes[k]["evidence"],
                    "before": before,
                    "after": after,
                }
            )
    assert len(audit) == 22
    misses = [
        sum(r["expected"] not in r[field] for r in audit)
        for field in ("before", "after")
    ]
    lines = [
        "# 第十阶段 · 谁的记忆被更新了？",
        "",
        "对第八阶段模拟年度库中全部 80 条已接受的替代边逐对重放。每次还原一个可见的旧节点，输入原摘要、本轮原话和证据。两组只比较写入，不用模型或向量排名。原库只读。",
        "",
        "|人工复核类别|边数|第九阶段覆盖旧节点|第十阶段覆盖旧节点|第十阶段独立保存|",
        "|---|---:|---:|---:|---:|",
    ]
    for label in ("跨主体", "同主体同属性", "不确定"):
        part = [r for r in rows if r["label"] == label]
        a, b = [
            sum(r[group]["replaced"] for r in part) for group in ("before", "after")
        ]
        lines.append(f"|{label}|{len(part)}|{a}|{b}|{len(part) - b}|")
    bad = [r for r in rows if r["label"] == "跨主体"]
    lines += [
        "",
        f"跨主体的 {len(bad)} 条边来自 {len({r['turn'] for r in bad})} 个新事件轮次。同一轮可能有多条重复边。M10 把相机电量与忘带存储卡连在一起，单独列为不确定。",
        "",
        "## 同一条输入的处理差异",
        "",
    ]
    for k in ("M50", "M112", "M61", "M70"):
        r = next(x for x in rows if x["id"] == k)
        action = "更新" if r["after"]["replaced"] else "独立记录"
        lines += [
            f"### {k} · {action}",
            "",
            f"- 旧证据　{r['old']}",
            f"- 新证据　{r['new']}",
            f"- 原摘要　{r['before']['stored']}",
            f"- 新存储　{r['after']['stored']}",
            "",
        ]
    lines += [
        "## 证据找对了，摘要里的人对吗？",
        "",
        f"固定第九阶段 22 道排班题的首位候选，只检查显示文字是否包含问题指定的名字。缺少目标姓名的条数由 {misses[0]} 降至 {misses[1]}。没有重排候选，也没有修改原节点。这个指标无法排除一句话里同时出现两人或班次错误。",
        "",
        "[逐题查看显示文字](history.json)",
        "",
        "## 如何解释",
        "",
        "人工标注按原话中的排班人、计划人、所属植物或项目判断。访客不同仍可能是在说同一盆植物。同主体同属性只代表允许更新，不判断两次计划是否应当分别保留。",
        "",
        "这是看过样本后开发的中文规则，实验提供了九个已知称呼。数据重复且没有独立标注者。结果只覆盖已接受的替代边，不衡量新记忆提取率、回答正确率或真实场景泛化。原库错误未回写修复。",
        "",
        "[逐边查看输入和输出](pairs.json) · [重放脚本](../stage10.py)",
    ]
    dest = ROOT / "stage10"
    dest.mkdir(exist_ok=True)
    (dest / "history.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    (dest / "pairs.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    (dest / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines[:10]))


if __name__ == "__main__":
    main()
