"""Recompute paired scores from the archived model proposals and separate annotations."""

from collections import Counter
from statistics import median

if __package__:
    from .stage11_logic import DIALOGUES, GROUPS, OUT, QUESTIONS, load, replay
    from .stage11_logic_labels import RATINGS
else:
    from stage11_logic import DIALOGUES, GROUPS, OUT, QUESTIONS, load, replay
    from stage11_logic_labels import RATINGS

KEYS = {
    "yao": [["4撤销3"], ["8撤销2"], ["8支持1"]],
    "preference": [["4限定2", "4支持2", "4补充2"], ["4限定3", "4支持3", "4补充3"]],
    "room": [["7撤销5"]],
    "handoff": [["5撤销3"], ["7撤销5"]],
}
TITLES = {"yao": "阿遥", "room": "会议室", "preference": "加班需求", "handoff": "证件"}
LABELS = {"A": "直接生成", "B": "独立审查", "C": "检索反例", "D": "检索后审查"}


def rate():
    selected = {g: set() for g in GROUPS}
    labels = {}
    detail = [
        "# 逐边复核",
        "",
        "按场景内的节点编号定位。组别列表示该关系最终出现在哪些组。判定根据当时可见的原话，事后的纠正不追溯改变评分。",
        "",
    ]
    for k in DIALOGUES:
        books = replay(k)
        detail.extend(
            [f"## [{TITLES[k]}](./{k}.json)", "", "|编号|原话轮|命题|", "|---|---|---|"]
        )
        for node, v in books["A"].at()["nodes"].items():
            detail.append(f"|{node}|{v['turn']}|{v['claim']}|")
        detail += ["", "|新 → 旧|组别|判定|依据|", "|---|---|---|---|"]
        for g, b in books.items():
            selected[g].update(
                (k, a[1:] + rel + d[1:]) for a, rel, d in b.at()["edges"]
            )
        for line in RATINGS[k].strip().splitlines():
            edge, flag, why = line.split(" ", 2)
            labels[k, edge] = flag
            groups = "".join(g for g in GROUPS if (k, edge) in selected[g])
            category = {"+": "合理", "-": "误连", "?": "存疑"}[flag]
            detail.append(f"|{edge}|{groups}|{category}|{why}|")
        detail.append("")
    if set(labels) != set.union(*selected.values()):
        raise ValueError("edge set changed; re-adjudicate new traces")
    return selected, labels, detail


def main():
    selected, labels, detail = rate()
    steps = [s for k in DIALOGUES for s in load(k)]
    answers = load("answers")
    lookup = {(r["g"], r["i"]): r for r in answers}
    assert len(answers) == len(lookup) == 64
    lines = [
        "# 第十一阶段 · 寻找反例和独立审查能减少误连吗？",
        "",
        f"模型 {load('config')['model']}，温度 0。四段对话共 {len(steps)} 轮，沿用 16 道选择题。读取时对明确的历史问题按当时轮次截断，节点用字母标识，来源用原话轮号。",
        "",
        "## 关系质量",
        "",
        "|组别|边数|合理|存疑|误连|严格正确率|宽松正确率|关键关系命中|疲惫误连|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    costs = [
        "## 问答与成本",
        "",
        "|组别|答案正确|答案和出处均正确|写入请求|写入输入 / 输出 Token|问答输入 / 输出 Token|总 Token|写入秒|问答秒|每轮写入中位秒|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for g, names in GROUPS.items():
        group = selected[g]
        c = Counter(labels[e] for e in group)
        n = len(group)
        key_count = sum(
            any((k, edge) in group for edge in alts)
            for k, cases in KEYS.items()
            for alts in cases
        )
        fatigue = sum(("preference", f"6支持{i}") in group for i in range(1, 4))
        lines.append(
            f"|{g} {LABELS[g]}|{n}|{c['+']}|{c['?']}|{c['-']}|{c['+'] / n:.1%}|{1 - c['-'] / n:.1%}|{key_count}/8|{fatigue}/3|"
        )
        calls = [
            [a for stage in names for a in s["calls"].get(stage, [])] for s in steps
        ]
        latencies = [sum(x["ms"] for x in step) for step in calls]
        writes = [r for items in calls for r in items]
        qa = [lookup[g, i] for i in range(16)]
        assert all(r["q"] == QUESTIONS[r["i"]][1] for r in qa)
        correct = [r for r in qa if r["response"]["answer"] == QUESTIONS[r["i"]][3]]
        cited = [r for r in correct if r["response"]["source"] in QUESTIONS[r["i"]][4]]
        a, b, d, e = [
            sum(req["usage"][pos] for req in items)
            for items in (writes, qa)
            for pos in (0, 1)
        ]
        costs.append(
            f"|{g}|{len(correct)}/16|{len(cited)}/16|{len(writes)}|{a:,} / {b:,}|{d:,} / {e:,}|{a + b + d + e:,}|{sum(latencies) / 1000:.1f}|{sum(x['ms'] for x in qa) / 1000:.1f}|{median(latencies) / 1000:.2f}|"
        )
    lines += [
        "",
        f"[评分规则](rubric.md)在运行前列出。对 {len(labels)} 条不同关系隐去组别后按同一口径复核，评价者是本次实验的开发助手，没有独立标注者。严格只计明确合理；宽松把存疑也计为合理。8 项关键关系只是预选的正例，不是全部合理边。最后一列越低越好。",
        "",
        "## 审查实际改动了什么",
        "",
        "|处理|新增合理 / 存疑 / 误连|删除合理 / 存疑 / 误连|",
        "|---|---|---|",
    ]
    for before, after in (("A", "B"), ("A", "C"), ("C", "D"), ("A", "D")):
        added = selected[after] - selected[before]
        deleted = selected[before] - selected[after]

        def describe(edges, labels=labels):
            c = Counter(labels[e] for e in edges)
            return " / ".join(str(c[flag]) for flag in "+?-")

        lines.append(f"|{before} → {after}|{describe(added)}|{describe(deleted)}|")
    lines += ["", "[逐条查看节点、关系判定和各组差异](audit.md)", ""] + costs
    actual = [
        a for s in steps for calls in s["calls"].values() for a in calls
    ] + answers
    lines += [
        "",
        f"计时是模型调用的等待时长之和，含结构重试。分组按独立运行估算，共用阶段分别归入对应组。四段之间以及问答并发，表中秒数不等于实际墙钟时间。去掉共享请求的重复计数，共 {len(actual)} 次已记录请求，输入 {sum(x['usage'][0] for x in actual):,} Token、输出 {sum(x['usage'][1] for x in actual):,} Token。",
        "",
        "## 为什么反例不一定能纠错",
        "",
        "- [加班需求第 6 轮](preference.json)检索回了第 4 轮关于倾诉和明确求助的条件，以及第 5 轮朋友的概括。但四组都把疲惫连向三种旧需求。问答模型仍答对最后一道，输出正确可能掩盖内部错误。",
        "- [阿遥第 2 轮](yao.json)检索目标擅自加上了职业互斥的假设。此前只说了开花店，不能排除兼职。C、D 仍把修飞机记成对开店的反驳。",
        "- [证件第 5 轮](handoff.json)中，C 给去海岛添加了三条关系，D 去掉了其中一条错误反驳，保留了两个无依据的补充。独立审查可以修正个别边，也会额外添加错误。",
        "- [会议室](room.json)的最终撤回四组都处理正确，群聊截图与新通知的关系却不稳定。",
        "",
        "## 实验边界",
        "",
        f"共同的直接生成器每轮只看 A 此前的图与历史原话。B 另开模型请求，输入历史原话、固定节点与候选关系，不提供生成理由。C 用模型挑选至多三个历史节点，程序返回对应原话，再由模型重写关系。{sum('search' in s['calls'] for s in steps)} 轮调用检索选择，其中 {sum(bool(s['found']) for s in steps)} 轮实际取回原话。D 对 C 结果再独立审查。审查器与生成器用同一模型，不共享对话。原始生成器已看到短对话全部原话，检索只重新聚焦旧证据。",
        "",
        "这是固定候选的配对测试，未让 B/C/D 改写节点或影响下一轮生成，也未验证长时间反馈。检索命中不等于找到了真反例。每题每组采样一次，细小分差不代表泛化优势。登山杖的第 4 轮只提证件，原口径允许第 2、3 轮。明确吐槽的处理规则按第 4 轮评分，第 2 轮描述的一次经历可作间接证据。",
        "",
        "## 逐题回答与引用轮号",
        "",
        "|题目|目标和可接受轮号|A|B|C|D|",
        "|---|---|---|---|---|---|",
    ]
    for i, (_, q, _, gold, refs) in enumerate(QUESTIONS):
        replies = [lookup[g, i]["response"] for g in GROUPS]
        lines.append(
            f"|{q}|{gold} {refs}|"
            + "|".join(f"{r['answer']} ({r['source']})" for r in replies)
            + "|"
        )
    lines += [
        "",
        "[原始问答](answers.json) · [提示词](config.json) · [运行代码](../../stage11_logic.py) · [离线评分](../../stage11_logic_score.py)",
    ]
    for file, content in (("report", lines), ("audit", detail)):
        (OUT / (file + ".md")).write_text("\n".join(content) + "\n", encoding="utf8")
    print("\n".join(lines[:33]))


if __name__ == "__main__":
    main()
