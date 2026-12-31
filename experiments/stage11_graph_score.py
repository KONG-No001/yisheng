"""Offline graph replay, comparisons and edge diagnostics."""

from collections import Counter

if __package__:
    from .stage11_graph_qa import DIALOGUES, MODES, OUT, QUESTIONS, graphs, load
else:
    from stage11_graph_qa import DIALOGUES, MODES, OUT, QUESTIONS, graphs, load


def main():
    books = graphs()
    qa = load(OUT / "answers.json")
    rows = qa["results"]
    by = {(r["mode"], r["i"]): r for r in rows}
    assert len(by) == len(rows) == len(QUESTIONS) * len(MODES)
    calls = [
        attempt
        for k in books
        for row in load(OUT / (k + ".json"))["steps"]
        for attempt in row["attempts"]
    ]
    diag = load(OUT / "diagnostic.json")
    lines = [
        "# 第十一阶段续 · 并存的认知能否改善回答？",
        "",
        f"沿用原来的四段对话、25 轮和 16 道选择题。{qa['model']} 从空图逐轮生成节点和关系，未见测试问题及参考答案。基线复用上次保存的认知版本，重新请求四组回答。每轮只处理该段对话。",
        "",
        "## 对照结果",
        "",
        "|给模型的材料|回答正确|回答与原话轮号都正确|16 题输入 Token|",
        "|---|---:|---:|---:|",
    ]
    for mode, label in MODES.items():
        group = [by[mode, i] for i in range(len(QUESTIONS))]
        assert all(x["q"] == QUESTIONS[x["i"]][1] for x in group)
        ok = [x for x in group if x["answer"]["answer"] == QUESTIONS[x["i"]][3]]
        cited = [x for x in ok if x["answer"]["source"] in QUESTIONS[x["i"]][4]]
        lines.append(
            f"|{label}|{len(ok)}/16|{len(cited)}/16|{sum(x['usage'][0] for x in group):,}|"
        )
    lines += [
        "",
        "节点组只提供命题与原话轮号。网络组另给边和撤销状态。按时间截取组仅在题目明确指定第 N 轮时截断，另外 11 题直接复用相同网络组的请求结果。字母组为事后追加，同时把 C1 等编号改成字母并显式标出原话轮号；不能把变化全归因于字母。所有组都不提供答案。",
        "",
        "完整网络没有稳定超过相同节点。历史截取避免了用后来撤销证件归属的消息回答第 3 轮问题。完整版本组仍有很强的表现。原话组上次为 16/16，本次为 15/16，同一设置也会波动。每题每组只采样一次，样本很小。",
        "",
        "## 网络实际生成了什么",
        "",
        "|对话与逐轮记录|节点|支持|反驳|补充|限定|撤销|被撤销的不同节点|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, title in zip(DIALOGUES, ["阿遥", "加班与需求", "会议室", "证件和登山杖"]):
        graph = books[k].at()
        counts = Counter(e[1] for e in graph["edges"])
        lines.append(
            f"|[{title}]({k}.json)|{len(graph['nodes'])}|"
            + "|".join(str(counts[r]) for r in ("支持", "反驳", "补充", "限定", "撤销"))
            + f"|{sum('withdrawn' in x for x in graph['nodes'].values())}|"
        )
    lines += [
        "",
        "- 阿遥的工作纠正只撤销修飞机的归属，花店与弟弟的存在仍然保留。晚饭被记录成孤立节点。多条撤销边可能指向同一目标。",
        "- 潜水证与登山杖分开记录。第 3 轮撤销原来的证书归属，第 4 轮另建新节点确认小叶。原节点维持已撤销，旧事实没有偷偷恢复。",
        "- 想安静、想吐槽、明早交稿要帮忙都留下来了。但复述朋友的概括被连成了反驳，疲惫也被误当作对三种不同需求的支持。",
        "- 会场正式更正只反驳了东楼通知，没有显式撤销它。撤回西楼更正时还需读第 6 轮未定的命题。关系标签本身不足以推断有效会场。",
        "",
        "### 单独检查最后一句“刚下班，今天好累”",
        "",
        "下图摘取原图中的三条支持边。不同场景都包含疲惫，但疲惫本身不足以证明今天是哪一种需求。",
        "",
        "```mermaid",
        "flowchart TB",
        '    F["第 6 轮 · 今天好累"] -->|支持| A["第 1 轮 · 想安静"]',
        '    F -->|支持| B["第 2 轮 · 想吐槽"]',
        '    F -->|支持| C["第 3 轮 · 请求排优先级"]',
        "```",
        "",
        "字母网络组曾答成明确要求，并引用第 3 轮。只在诊断用的请求副本里去掉这三条边，问题、节点、其余关系和参数保持一致。",
        "",
    ]
    for trim in (False, True):
        group = [r for r in diag["rows"] if r["trim"] == trim]
        success = sum(
            r["answer"]["answer"] == QUESTIONS[15][3]
            and r["answer"]["source"] in QUESTIONS[15][4]
            for r in group
        )
        lines.append(
            f"- {'去掉三条支持边' if trim else '保留原图'}时，答对且引用第 6 轮共 {success}/{len(group)} 次。"
        )
    lines += [
        "",
        "[诊断原始记录](diagnostic.json)。这是看过错误后挑出的单例，同一问题重复请求不代表独立样本。原图未作修正。",
        "",
        "## 每道题的回答（括号内为模型引用的原话轮号）",
        "",
    ]
    for title, keys in [
        ("旧方案重测", list(MODES)[:4]),
        ("数字编号对照", list(MODES)[4:7]),
        ("字母编号和显式来源", list(MODES)[7:]),
    ]:
        lines.extend(
            [
                f"### {title}",
                "",
                "|问题|目标|" + "|".join(MODES[m] for m in keys) + "|",
                "|---|---|" + "---|" * len(keys),
            ]
        )
        for i, (_, q, _, gold, refs) in enumerate(QUESTIONS):
            answers = [by[m, i]["answer"] for m in keys]
            lines.append(
                f"|{q}|{gold} {refs}|"
                + "|".join(f"{r['answer']}（{r['source']}）" for r in answers)
                + "|"
            )
        lines.append("")
    lines += [
        "## 成本与边界",
        "",
        f"构图使用 {len(calls)} 次请求，输入 {sum(x['usage'][0] for x in calls):,} Token，输出 {sum(x['usage'][1] for x in calls):,} Token。主对照实际请求 {sum('reused' not in r for r in rows)} 次，诊断另有 {len(diag['rows'])} 次。表中各组输入量按完整 16 题计算，不能直接加总为计费量。",
        "",
        "原话连续片段校验提供可追溯性，不验证观点或关系是否正确。五类边由模型产生。支持、反驳、补充、限定会形成分类索引，撤销改变节点生效状态。没有设定权重。模型回答时仍需理解边的含义。当前按旧节点逐轮追加，能查询过去的图，没有把新逻辑写入默认引擎或重跑年度实验。",
        "",
        "[完整回答](answers.json) · [构图提示](config.json) · [图实现](../../../yisheng/cognition_graph.py) · [上一轮](../report.md)",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines[:17]))


if __name__ == "__main__":
    main()
