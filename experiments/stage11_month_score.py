"""Offline audit and readable timeline for both month traces."""

import json
from collections import Counter

if __package__:
    from .stage11_hypotheses import FILE, replay
    from .stage11_month import OUT, ROOT, TRACE, PendingGraph, apply, days, verdict
else:
    from stage11_hypotheses import FILE, replay
    from stage11_month import OUT, ROOT, TRACE, PendingGraph, apply, days, verdict


def usage(calls):
    return f"归档 {len(calls)} 次调用，输入 {sum(c['usage'][0] for c in calls)} Token，输出 {sum(c['usage'][1] for c in calls)} Token。"


def report():
    data = json.loads(TRACE.read_text(encoding="utf8"))
    extra = json.loads(FILE.read_text(encoding="utf8"))
    texts = days()
    assert len(texts) == 30 and texts == [
        x[1]
        for x in json.loads((ROOT / "stage8/inputs.json").read_text(encoding="utf8"))[
            :30
        ]
    ]
    for d in [data, extra]:
        assert [s["quote"] for s in d["steps"]] == texts
    graph = PendingGraph()
    calls = []
    timeline = []
    checks = []
    for n, s in enumerate(data["steps"], 1):
        old = graph.at()["pending"]
        before = len(graph.history)
        apply(graph, s)
        view = graph.at()
        calls.extend(s["writer"])
        for r in s["reviews"]:
            calls.append(r["judge"])
            if r["edge"] in old:
                raw = verdict(r["judge"]["response"])
                assert ("anchor" in r) == (raw != "证据不足")
                reason = ""
                if "anchor" in r:
                    calls.append(r["anchor"])
                    reason = r["anchor"]["response"]["reason"]
                checks.append(
                    (
                        n,
                        " ".join(r["edge"]),
                        raw,
                        graph.history[tuple(r["edge"])][-1][1],
                        reason,
                    )
                )
        timeline.append(
            f"|{n}|{s['quote']}|{len(view['nodes'])}|{len(graph.history) - before}|{len(old)}|{len(view['edges'])}|{len(view['rejected'])}|{len(view['pending'])}|"
        )
    first = Counter(log[0][1] for log in graph.history.values())
    change = Counter(c[2] for c in checks)
    lines = [
        "# 第十一阶段 · 一个月后，哪些关系经得住复审？",
        "",
        f"模型 {data['model']}。按 [原始月份](../../month.py) 顺序从空图写入，每天只给截至当天的用户原话和已有图。没有预设人物、结论或评分答案。初审沿用 E3，复审将时间改成截至今天，保持命题、方向、关系类型不变。包括只有提问的日子，每天复审全部待确认边。已成立或否决的边停止复审，后续修正靠新边。",
        "",
        f"初审共 {len(graph.history)} 条，成立 {first['成立']}，不成立 {first['不成立']}，证据不足 {first['证据不足']}。共复审 {len(checks)} 次，其中模型给出成立 {change['成立']} 次、不成立 {change['不成立']} 次。每次拟改判另请同一模型核对当日证据，再由程序验证逐字引用。实际改判 {sum(x[3] != '证据不足' for x in checks)} 次。初审统计来自同一组候选，没有独立重跑对照。模型判决不代表人工正确率。",
        "",
        usage(calls) + " [逐日原始记录](trace.json)",
        "",
        "## 每日状态",
        "",
        "节点和后三列为累计值。否决只针对关系，不删除两端经历。",
        "",
        "|日|原话|节点|新边|复审|成立|否决|待确认|",
        "|---|---|---|---|---|---|---|---|",
        *timeline,
        "",
        "## 全部候选关系",
        "",
        "|日|新命题|关系|旧命题|初审|月末|",
        "|---|---|---|---|---|---|",
    ]
    nodes = view["nodes"]
    for (a, k, b), log in graph.history.items():
        lines.append(
            f"|{log[0][0]}|{a} {nodes[a]['claim']}|{k}|{b} {nodes[b]['claim']}|{log[0][1]}|{log[-1][1]}|"
        )
    lines += [
        "",
        "## 逐次复审",
        "",
        "|日|关系|模型原判|核验后|拟改判时的核验理由|",
        "|---|---|---|---|---|",
    ]
    lines.extend("|" + "|".join(map(str, row)) + "|" for row in checks)
    steps = extra["steps"]
    pending = replay(steps)
    hypotheses = {}
    calls = []
    ignored = 0
    for n, s in enumerate(steps, 1):
        calls.append(s["proposal"])
        raw = s["proposal"]["response"]
        ignored += len(raw["review"]) - len(s["reviews"])
        if raw["hypothesis"]:
            hypotheses[n] = [raw["hypothesis"], [], "待确认"]
        for r in s["reviews"]:
            calls.append(r["judge"])
            h = hypotheses[r["id"]]
            h[1].append(str(n))
            if "cite" in r:
                calls.append(r["cite"])
                fragment = r["cite"]["response"]["evidence"]
                if fragment.strip():
                    h[2] = f"第{n}天 {verdict(r['judge']['response'])}，{fragment}"
    lines += [
        "",
        "## 独立补测 · 让模型提出可验证的猜想",
        "",
        f"同一批原话，另起空库，每天模型最多提出一条假设，选择可能相关的旧假设逐条核验。忽略 {ignored} 个无效或重复选择。假设编号为提出日。共 {len(hypotheses)} 条，月末待确认 {len(pending)} 条。未被选中不等于经过审查。此表不回写主图，也不计入 E3 成绩。",
        "",
        usage(calls)
        + " 中断前未写入存档的请求不计入。参见[补测原始记录](hypotheses.json)。",
        "",
        "|提出日|模型猜想|复审日|结果及依据|",
        "|---|---|---|---|",
    ]
    lines.extend(
        f"|{n}|{h}|{'、'.join(log) or '无'}|{status}|"
        for n, (h, log, status) in hypotheses.items()
    )
    probes = json.loads((OUT / "probes.json").read_text(encoding="utf8"))
    lines += [
        "",
        "## 事后诊断 · 人工拆成可单独验证的命题",
        "",
        "看过结果后人工选择命题和两次检查日期，使用补测的判断和取证提示。每次仅提供截至该日的原话。部分命题包含后来的信息，用来测试识别证据的能力，不能算作模型自主形成的认知。[原始判断和核验理由](probes.json)",
        "",
        "|命题|首次核验后|复查日|复查原判|核验后|摘录或拦截原因|",
        "|---|---|---|---|---|---|",
    ]
    for row in probes["rows"]:
        a, b, q = row["probe"]
        for day in [a, b]:
            r = row[str(day)]
            status = verdict(r["judge"]["response"])
            cite = r.get("cite", {}).get("response", {})
            fragment = cite.get("evidence", "")
            assert fragment in texts[day - 1]
            assert r["result"] == (status if fragment.strip() else "证据不足")
        lines.append(
            f"|{q}|第{a}天 {row[str(a)]['result']}|{b}|{status}|{r['result']}|{fragment or cite.get('reason', '')}|"
        )
    lines += [
        "",
        "## 本次结果解读",
        "",
        "第 12 天产生的 C20 补充 C9 把小林去深圳的意愿与夜班相连。第 16 天用户要做汇报，模型改判不成立；第 18 天小林转白班，又判成立。两次都没解释去深圳和夜班的联系。其余两条待确认边涉及第 23 天的自我提问，提问不能直接证明偏好。三条均留在待确认区。",
        "",
        "第 20 天的新节点 C34、C35 限定第 19 天的烦躁原因。旧经历仍然存在。第 25 天家人已知和第 1 天未告知也可以同时为真。初审通过的边仍需抽查，例如第 16 天要求列动作能否补充第 4 天只想说两句，依据偏弱。",
        "",
        "补测复审共 "
        + str(sum(len(t["reviews"]) for t in steps))
        + " 次。模型常把行为和动机写进同一条假设，还会用“他”混淆主体。H1 的“近期主动”没有得到充分证明。事后诊断显示，拆开后能确认家里已知，也能用第 20 天的原话否定工作量解释并确认目标变化。核验仍有漏判，第 18 天的白班原话被误拦，第 27 天的反例也被当成不能支持原假设而拦截。后续宜分开提取支持和反驳证据，再判断方向。",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(first, change, len(pending), len(hypotheses))


if __name__ == "__main__":
    report()
