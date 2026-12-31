"""Regenerate the comparison from the saved decisions and responses."""

import json

if __package__:
    from .stage11_qa import MODES, OUT, QUESTIONS, snapshots
else:
    from stage11_qa import MODES, OUT, QUESTIONS, snapshots


def main():
    views = snapshots()
    data = json.loads((OUT / "answers.json").read_text(encoding="utf8"))
    rows = data["results"]
    assert len(rows) == len(MODES) * len(QUESTIONS)
    lines = [
        "# 第十一阶段 · 记住原话，再保留每次理解",
        "",
        f"模型 {data['model']}。四段新编的独立对话，共 25 轮。先逐轮生成认知，再从存档恢复，每道题单独发起请求。模型在写入时不知道问题或参考答案。下面的 Token 数只统计回答 16 道题的输入，不包含形成认知的额外成本。",
        "",
        "|只读输入|答案正确|答案与原话轮号均正确|输入 Token|",
        "|---|---:|---:|---:|",
    ]
    answers = [[] for _ in QUESTIONS]
    for mode, label in MODES.items():
        chosen = [r for r in rows if r["mode"] == mode]
        assert sorted(x["i"] for x in chosen) == list(range(len(QUESTIONS)))
        exact = cited = 0
        for x in chosen:
            i = x["i"]
            _, question, _, want, allowed = QUESTIONS[i]
            assert question == x["q"]
            ans = x["answer"]["answer"]
            turn = x["answer"]["source"]
            exact += ans == want
            cited += ans == want and turn in allowed
            answers[i].append(f"{ans}（{turn}）")
        lines.append(
            f"|{label}|{exact}/16|{cited}/16|{sum(x['usage'][0] for x in chosen):,}|"
        )
    print("\n".join(lines[:9]))
    lines += [
        "",
        "## 结果怎么读",
        "",
        "- 原话加最新认知组将第 4 轮的同一人判断答成了否，仍引用第 4 轮。结果符合后来解释倒灌到早期判断的表现，单次回答不足以确定因果。",
        "- 阿遥的第 3 轮引起怀疑，第 4 轮解释为玩笑。第 6 轮撤销的是哥哥兼修飞机的解释，双胞胎弟弟仍然存在。原话没有被删除。",
        "- 会场先冲突，再确认西楼，最后撤回确认。此时应保留未定状态，不能自动恢复到东楼。",
        "- 潜水证发生反复纠正，登山杖仍归小叶。认知版本组虽答对登山杖的归属，却引用了只谈证件的第 4 轮。版本写入轮和事实证据轮需要分开。",
        "- 用户想吐槽和请求安排任务可以都成立。模型曾标成冲突，后来最新认知只留下当下需求未明，丢失了先前的条件偏好。每个主题只留一句当前结论不够。",
        "",
        "## 如何复核",
        "",
        "每题的四组输入均取自同一段结束时的快照。原话组看全部用户原话。最新认知组只看最后一个版本。认知版本组看历次解释及引用编号，不含原文。第四组是追加对照，读取原话及最新版本。所有组都使用相同选项，可答未知。出处按预定轮号精确匹配，未验证模型是否碰巧猜对。短对话存在天花板效应，问题由开发者按本次材料拟定，没有独立盲测。",
        "",
        "|问题|答案和可接受轮号|原话|最新认知|认知版本|原话和最新认知|",
        "|---|---|---|---|---|---|",
    ]
    for i, (_, q, _, answer, turns) in enumerate(QUESTIONS):
        lines.append("|" + "|".join([q, f"{answer} {turns}", *answers[i]]) + "|")
    lines.extend(
        [
            "",
            "## 逐轮认知",
            "",
            "版本只引用原话编号。refs 是模型列出的依据，against 是相反或曾被推翻的说法。单轮可能含多项陈述，允许同时出现于两栏。校验只保证编号存在，不保证语义成立。状态是模型的标签，确认不等于外部核实。",
        ]
    )
    calls = []
    for case, title in (
        ("yao", "阿遥"),
        ("room", "会场"),
        ("preference", "加班偏好"),
        ("handoff", "证件和登山杖"),
    ):
        lines += [
            "",
            f"### [{title}]({case}.json)",
            "",
            "|轮|原话|版本和状态|当时的认识|依据|反向引用|",
            "|---|---|---|---|---|---|",
        ]
        steps = json.loads((OUT / (case + ".json")).read_text(encoding="utf8"))
        for n, row in enumerate(steps, 1):
            calls.extend(row["attempts"])
            v = row["version"]
            lines.append(
                f"|{n}|{row['quote']}|"
                + (
                    f"V{v['v']} {v['state']}|{v['claim']}|{v['refs']}|{v['against']}|"
                    if v
                    else "保留上版|没有通过校验的新解释|—|—|"
                )
            )
    lines += [
        "",
        "## 成本和失败记录",
        "",
        f"最终归档包含 {sum(len(v['认知版本']) for v in views.values())} 个版本。写入阶段共 {len(calls)} 次已存档请求，输入 {sum(a['usage'][0] for a in calls):,} Token、输出 {sum(a['usage'][1] for a in calls):,} Token。另有 {len(rows)} 次只读问答。开发调试中未完成和被重跑的请求不在统计内。",
        "",
        "早期协议禁止同一原话同时充当依据和反向引用，无法表示同一句话内的冲突。修改协议后重新生成。阿遥最后一轮说晚饭吃面，模型三次返回与本轮缺少引用关联的版本，程序保留原话并沿用上一版。这是校验兜底，不能算模型主动忽略噪声。",
        "",
        "单主题原型保留所有原话和版本，每次形成新认识都要重新读入。尚未接入全年主库，没有自动级联修复其他主题或节省长上下文的证据。",
        "",
        "[写入提示](config.json) · [问答原始结果](answers.json) · [原型](../../yisheng/cognition.py)",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
