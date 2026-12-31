"""Rebuild every view, audit assignment changes and score independent probes offline."""

import json

from yisheng.ledger import IdentityLedger

if __package__:
    from .stage10_repair import CASES
    from .stage10_repair_qa import MODES, OUT, QUESTIONS, load
else:
    from stage10_repair import CASES
    from stage10_repair_qa import MODES, OUT, QUESTIONS, load

# Target relations at selected turns; a missing link is not the same as a pending link.
CHECKS = [
    ("alias", 2, "不同称呼不能提前合并", [[1], [2]], []),
    ("alias", 5, "别名和明确代词", [[1, 2, 4, 5]], []),
    ("same", 3, "邻居后紧跟的他", [[1], [2, 3]], []),
    ("same", 5, "同名电脑应暂挂", [[1, 4], [2, 3]], [5]),
    ("same", 6, "电脑改归邻居", [[1, 4], [2, 3, 5]], []),
    ("split", 4, "按当时确认合并", [[1, 2, 4]], []),
    ("split", 5, "拆开医院和剧团", [[1, 4], [2]], []),
    ("split", 7, "拆分后继续指代", [[1, 4], [2, 6, 7]], []),
    ("pronoun", 4, "姐妹歧义应暂挂", [[1], [2]], [4]),
    ("pronoun", 7, "澄清后关联车票", [[1, 4, 6], [2, 7]], []),
    ("retract", 2, "两个称呼先分开", [[1], [2]], []),
    ("retract", 3, "确认合并", [[1, 2]], []),
    ("retract", 5, "撤销误合并", [[1], [2, 4]], []),
    ("retract", 8, "弟弟的别名与新事实", [[1, 6], [2, 4, 8]], []),
    ("implicit", 6, "同事和老师分开", [[1, 3], [2, 5, 6]], []),
    ("move", 5, "仅转移证书", [[1, 4], [2, 3]], []),
    ("move", 6, "不连带改写兴趣", [[1, 4], [2, 3, 6]], []),
    ("ambiguous", 5, "两件未消歧的礼物", [[1], [2]], [3, 4]),
    ("clues_split", 5, "碰面后回溯拆分", [[1, 3], [2, 5]], []),
    ("clues_merge", 4, "网名与本名合并", [[1, 2, 4]], []),
]


def replay(folder):
    histories = {}
    for k, inputs in CASES.items():
        steps = load(folder, k)
        assert [s["text"] for s in steps] == inputs
        net = IdentityLedger()
        for step in steps:
            for attempt in step["attempts"]:
                try:
                    delta = net.apply(step["text"], attempt["raw"])
                except (KeyError, TypeError, ValueError) as exc:
                    assert str(exc) == attempt["error"]
                else:
                    assert "error" not in attempt
            if step["delta"].get("held"):
                delta = net.apply(
                    step["text"],
                    {"fact": "", "people": net.people, "pending": net.pending},
                )
                delta["held"] = True
            assert json.loads(json.dumps([net.view(), delta])) == [
                step["view"],
                step["delta"],
            ]
        histories[k] = steps
    return histories


def correct(view, groups, pending):
    expected = {i for g in groups for i in g} | set(pending)
    actual = [sorted(expected.intersection(ids)) for name, ids in view["people"]]
    return (
        sorted(g for g in actual if g) == sorted(groups)
        and sorted(expected.intersection(view["pending"])) == pending
    )


def main():
    logs = {mode: replay(folder) for mode, folder in MODES.items()}
    results = load(OUT, "probes")["results"]
    totals = [0, 0]
    finals = [0, 0]
    rows = []
    for key, n, title, groups, pending in CHECKS:
        values = []
        for idx, mode in enumerate(MODES):
            v = logs[mode][key][n - 1]["view"]
            ok = correct(v, groups, pending)
            totals[idx] += int(ok)
            finals[idx] += int(ok and n == len(CASES[key]))
            values.append("通过" if ok else "未通过")
        rows.append(
            f"|[{title}]({key}.json) · [复核](review/{key}.json)|{n}|{values[0]}|{values[1]}|"
        )
    answers = []
    scores = [0, 0]
    for case, n, q, answer, refs in QUESTIONS:
        values = []
        for i, mode in enumerate(MODES):
            r = next(
                x
                for x in results
                if (x["case"], x["n"], x["mode"], x["q"]) == (case, n, mode, q)
            )
            pred = r["reply"]
            ok = pred["answer"] == answer and sorted(pred["refs"]) == refs
            scores[i] += int(ok)
            values.append(f"{pred['answer']} {pred['refs']}")
        answers.append(f"|{case} · {n}|{q}|{answer} {refs}|{values[0]}|{values[1]}|")
    lines = [
        "# 第十阶段 · 认错人后，能改回来吗？",
        "",
        f"DeepSeek V4 Flash。两组各从空记忆开始，分别跑 10 段独立对话、{sum(map(len, CASES.values()))} 轮。没有预装姓名或正确分组。基础组看已提取的事实、分组、历史说明和最近两句。复核组另看每条事实的原文，并被要求只改证据涉及的归属。两组都由模型提出全部分组，程序只检查结构和引文。",
        "",
        "|指标|基础组|复核组|",
        "|---|---:|---:|",
        f"|分组检查点|{totals[0]}/20|{totals[1]}/20|",
        f"|末轮目标事实分组|{finals[0]}/10|{finals[1]}/10|",
        f"|只读判断和两条事实引用同时正确|{scores[0]}/20|{scores[1]}/20|",
        "",
        "## 具体发生了什么",
        "",
        "- 阿宁案例第 5 轮撤销了事实 1 与 2、2 与 4 的同人关系。听诊器仍归医院那位，演话剧归另一位。后续订戏服也回到了剧团这条线上。",
        "- 证书案例第 5 轮，基础组把潜水证从小叶改给小何，却连带把第 2 轮小何喜欢潜水移给小叶。复核组只转移第 3 轮的证书。两组都能答对证书和登山杖是否同人，所以还需要查未涉及的事实。",
        "- 两组都在明确说明前就把小林与林晓合并，后来碰巧得到确认。同名小周买电脑时，两组也都先猜成同事。复核组在姐妹案例里把有歧义的她猜成妹妹，后续澄清后改回姐姐。",
        "- 补测中，阿遥两人碰面的线索让两组拆开旧事实。基础组把共同碰面只挂给了其中一人。网名组到第 4 轮才合并，标签都漏了海鸥。分组正确不保证别名可用于检索。复核组第 3 轮曾三次引用空事实，因而中止。增加保留旧分组的失败处理后仅重跑该段，重跑时该轮依然失败，原话保留，下一轮完成合并。",
        "",
        "## 逐轮检查",
        "",
        "每个检查点仅比较指定事实的同人分组和待定集合，不比较标签文字。苏州比赛的他按最近明确对象邻居评分；保守地暂挂也有合理性。网名关联是根据账号和头像推断，不能作为现实身份认证。",
        "",
        "|场景和逐轮轨迹|轮|基础组|复核组|",
        "|---|---:|---|---|",
        *rows,
        "",
        "## 只读问答",
        "",
        "每题仅提供当轮已存事实及分组，不提供原话、后续澄清和答案。引用编号是事实轮号。按当时已知信息评分。第 2 轮老贺与贺师傅按两份独立档案记为不同人，但未知也是合理回答，表中保留原评分。",
        "",
        "|场景与轮|问题|目标|基础组|复核组|",
        "|---|---|---|---|---|",
        *answers,
        "",
        "## 限制",
        "",
        "这是短对话开发集。复核提示参考了基础组的失败，两段线索补测是在初测后加入的。问题与检查点由开发者设计，分数用于逐例定位问题。每轮最多一条新事实，轮号在段内唯一。只撤销由当前分组派生的同人关系，没有清理任意自由文本归纳、旧向量库或已发出的回答。没有重跑全年主引擎。",
        "",
        "[问答原始输出](probes.json) · [基础提示](config.json) · [复核提示](review/config.json) · [运行脚本](../../stage10_repair.py) · [离线评分](../../stage10_repair_score.py)",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines[:9]))


if __name__ == "__main__":
    main()
