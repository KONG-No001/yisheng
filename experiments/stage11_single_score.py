"""Rebuild the accepted subgraphs, compare prior ratings, and check context controls."""

from collections import Counter
from statistics import mean

if __package__:
    from .stage11_logic import GROUPS
    from .stage11_logic_score import KEYS, LABELS, TITLES, rate
    from .stage11_single import (
        DIALOGUES,
        OUT,
        QUESTIONS,
        candidates,
        load,
        read,
        replay,
        verdict,
    )
else:
    from stage11_logic import GROUPS
    from stage11_logic_score import KEYS, LABELS, TITLES, rate
    from stage11_single import (
        DIALOGUES,
        OUT,
        QUESTIONS,
        candidates,
        load,
        read,
        replay,
        verdict,
    )

MAIN = ("E1", "E2", "E3", "P1", "P2", "P3")
ORDER = ("E1", "E0", "E2", "E3", "P1", "P0", "P2", "P3")


def audit():
    selected, labels, _ = rate()
    old = selected["A"]
    trials = read("reviews") + read("padding")
    assert len(trials) == len(old) * len(ORDER) == 312
    expected = {(case, edge): p for case, edge, p in candidates()}
    lookup = {}
    for group in ORDER:
        rows = [r for r in trials if r["group"] == group]
        graph = replay(rows)
        selected[group] = set()
        for r in rows:
            k = (r["case"], r["edge"])
            payload = r["payload"].copy()
            if group.endswith("0"):
                assert payload.pop("占位请忽略").isdigit()
            assert (
                payload == expected[k]["E" + ("1" if group.endswith("0") else group[1])]
            )
            v = verdict(r["calls"][-1]["response"])
            lookup[group, k] = v
            if v == "成立":
                selected[group].add(k)
        assert (
            selected[group]
            == {
                (case, a[1:] + rel + b[1:])
                for case, g in graph.items()
                for a, rel, b in g.at()["edges"]
            }
            <= old
        )
    return selected, labels, lookup, trials


def main():
    selected, labels, decisions, trials = audit()
    previous = load("answers")
    probes = read("answers")
    assert len(probes) == 96
    names = {
        **LABELS,
        **{
            g: ("Flash" if g[0] == "E" else "Pro")
            + " · "
            + read("config")["modes"]["E" + g[1]]
            for g in MAIN
        },
    }
    lines = [
        "# 逐条审查 · 限制输出能否减少误连？",
        "",
        "沿用[原实验](../logic/report.md)四段 25 轮对话和 A 组 39 条候选。每个请求独立审一条关系。模型只能输出成立、不成立、证据不足。只让成立的原边生效，其余保留记录，不能改节点、换类型、补边或影响下一轮生成。评分沿用[逐边标注](../logic/audit.md)，没有把标注或参考答案提供给审查器。",
        "",
        "## 保留下来的关系",
        "",
        "|组别|处理|保留|合理|存疑|误连|严格精确率|关键关系|疲惫误连|",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    perf = [
        "## 回答和消耗",
        "",
        "同一组 16 道题，回答模型固定为 DeepSeek V4 Flash，按显式时间截断，节点用字母。A–D 引用既有归档。E 和 P 复用 A 组生成成本，追加逐边请求和新问答。时间按各阶段 API 请求等待时间累加，不是并行墙钟时间。不同模型的 Token 不代表相同费用。",
        "",
        "|组别|答案正确|含出处正确|写入输入 / 输出 Token|问答输入 / 输出 Token|合计 Token|写入秒|问答秒|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    steps = [s for k in DIALOGUES for s in load(k)]
    for g, name in names.items():
        edges = selected[g]
        c = Counter(labels[k] for k in edges)
        keys = sum(
            any((case, e) in edges for e in options)
            for case, items in KEYS.items()
            for options in items
        )
        fatigue = sum(("preference", f"6支持{i}") in edges for i in range(1, 4))
        lines.append(
            f"|{g}|{name}|{len(edges)}|{c['+']}|{c['?']}|{c['-']}|{c['+'] / len(edges):.1%}|{keys}/8|{fatigue}/3|"
        )
        writes = [
            a
            for s in steps
            for stage in GROUPS.get(g, GROUPS["A"])
            for a in s["calls"].get(stage, [])
        ] + [a for r in trials if r["group"] == g for a in r["calls"]]
        qa = [r for r in previous + probes if r["g"] == g]
        assert sorted(r["i"] for r in qa) == list(range(16))
        assert all(r["q"] == QUESTIONS[r["i"]][1] for r in qa)
        correct = [r for r in qa if r["response"]["answer"] == QUESTIONS[r["i"]][3]]
        cited = sum(r["response"]["source"] in QUESTIONS[r["i"]][4] for r in correct)
        a, b, d, e = [
            sum(r["usage"][i] for r in batch) for batch in (writes, qa) for i in (0, 1)
        ]
        t, u = [sum(r["ms"] for r in batch) / 1000 for batch in (writes, qa)]
        perf.append(
            f"|{g}|{len(correct)}/16|{cited}/16|{a:,} / {b:,}|{d:,} / {e:,}|{a + b + d + e:,}|{t:.1f}|{u:.1f}|"
        )
    lines += [
        "",
        "严格精确率只将原标注为合理的边视为正确。A 有 26 条合理、7 条存疑、6 条误连。判断更保守也可能提高精确率，需同时看保留的合理边数量。原标注的存疑指关系解释有分歧，与审查器的证据不足不是同一个概念。",
        "",
        "## 是上下文过短，还是缺少证据？",
        "",
        "|组别|审查输入|平均输入 Token|成立|不成立|证据不足|合理边保留|明确误连放行|",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for g in ORDER:
        rows = [x for x in trials if x["group"] == g]
        size = mean(x["calls"][0]["usage"][0] for x in rows)
        c = Counter(decisions[g, k] for k in selected["A"])
        flags = Counter(labels[k] for k in selected[g])
        mode = {
            "0": "命题加数字占位",
            "1": "仅两个命题",
            "2": "加两端原话",
            "3": "加截至当轮全部原话",
        }[g[1]]
        lines.append(
            f"|{g}|{mode}|{size:.1f}|{c['成立']}|{c['不成立']}|{c['证据不足']}|{flags['+']}/26|{flags['-']}/6|"
        )
    lines += [
        "",
        "E 用 Flash，P 用 Pro。0 组是看过主实验后追加的长度诊断，按每条全原话输入的 Token 数给仅命题组加数字占位，没有新证据，不参与问答。占位也可能干扰注意力。首轮占位实验因输出格式不匹配中止，加入同样的格式重试机制后重跑，统计只含完整归档。",
        "",
        "1. 对 Flash 而言，给两端原话比只增加长度多保留了 9 条合理边。Pro 同样多保留了 4 条。两个模型都无法单凭更长的输入恢复相同数量的合理关系。",
        "2. E3 将原来的 6 条明确误连全部挡住，但仍放行 6 条存疑边，还损失 6 条合理关系。8 项关键变化保住了，不等于没有误删。",
        "3. 给足上下文后，Pro 没有稳定超过 Flash。它在部分引用题上更好，但审查仍会放行疲惫相关的误连。回答环节始终由 Flash 完成，不能将问答分差全部归因于审查器。",
        "4. 仅命题的 E1 虽然拦下三条疲惫误连，最终却回答用户明确要求建议。删除错误联系不保证模型理解正确。",
        "",
        "每条关系每个条件采样一次。四段旧对话、同一模型系列和既有开发者标注只能提供局部证据。这里测的是单次请求里提供的信息量，未测试批大小或更长历史，也没有重跑跨轮反馈。",
        "",
    ] + perf
    actual = probes + [a for row in trials for a in row["calls"]]
    lines += [
        "",
        f"本轮完整存档共 {len(actual)} 次新请求，输入 {sum(x['usage'][0] for x in actual):,} Token，输出 {sum(x['usage'][1] for x in actual):,} Token，含长度对照，不重复计入旧库。",
        "",
        "[逐边判定与错题](details.md) · [审查记录](reviews.json) · [长度诊断](padding.json) · [原始回答](answers.json) · [提示与模型](config.json)",
    ]
    detail = [
        "# 同一条边的判定",
        "",
        "E 为 Flash，P 为 Pro。1 仅看命题，0 加数字占位，2 加两端原话，3 加全部可见原话。前两列可对照[原命题及判定依据](../logic/audit.md)。",
        "",
        "|场景|关系|原标注|" + "|".join(ORDER) + "|",
        "|---|---|---|" + "---|" * len(ORDER),
    ]
    for k in sorted(selected["A"]):
        original = {"+": "合理", "-": "误连", "?": "存疑"}[labels[k]]
        detail.append(
            f"|{TITLES[k[0]]}|{k[1]}|{original}|"
            + "|".join(decisions[g, k] for g in ORDER)
            + "|"
        )
    detail += [
        "",
        "## 未答对或未按原口径引用的题目",
        "",
        "|组别|问题|目标|模型回答|",
        "|---|---|---|---|",
    ]
    for r in previous + probes:
        _, q, _, gold, refs = QUESTIONS[r["i"]]
        a = r["response"]
        if a["answer"] != gold or a["source"] not in refs:
            detail.append(f"|{r['g']}|{q}|{gold} {refs}|{a['answer']} ({a['source']})|")
    for name, body in [("report", lines), ("details", detail)]:
        (OUT / (name + ".md")).write_text("\n".join(body) + "\n", encoding="utf8")
    print("\n".join(lines[:17] + perf[5:]))


if __name__ == "__main__":
    main()
