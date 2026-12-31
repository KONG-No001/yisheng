"""Offline event and question audit. Expected groups never enter the model."""

from collections import Counter
from dataclasses import asdict

if __package__:
    from .stage12_lineage import persist
    from .stage12_lineage_qa import context, grounded
    from .stage12_replay import MODES, OUT, TRACE, materialize, read, schedule
else:
    from stage12_lineage import persist
    from stage12_lineage_qa import context, grounded
    from stage12_replay import MODES, OUT, TRACE, materialize, read, schedule

FALSE = {"H01", "H04", "H06", "H07", "H08", "H10"}
TRUE = {"H02", "H05", "H09"}
NAMES = [
    "直接采信",
    "只隔离",
    "首轮检索与复核",
    "追加双向检索",
    "独立核验与时间检查",
    "旧库可见后再清理",
]


def calls(obj):
    if isinstance(obj, dict):
        if "usage" in obj:
            yield obj["usage"]
        else:
            for v in obj.values():
                yield from calls(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from calls(v)


def report():
    modes = {m: materialize(m) for m in MODES}
    book = modes["guard"]
    plan = schedule()
    qa = read(OUT / "qa.json")
    cited = read(OUT / "cited.json")
    raw = read(TRACE)
    usages = list(
        calls([raw, read(OUT / "dual.json"), read(OUT / "isolated.json"), qa, cited])
    )
    lines = [
        "# 第十二阶段 · 污染注入、隔离与恢复",
        "",
        "## 实验范围",
        "",
        "逐日回放 [D 组](../report.md) 的 30 条原话、82 个原子、9 条概念关系和 1 条反推假设。每条原话是一个来源，原子、关系及改写节点都引用其父节点。每天先加入当日样本，再处理当日证据。没有把未来对话给模型。",
        "",
        "人为增加 10 条压力测试命题，六条错误、三条后文可证实、一条外套颜色未知。其中两条错误在提出当天就和原话冲突，四条要等后文才能推翻。D 组的自然假设另计。每条命题交给模型连续改写两次，测试三代记录会不会被误当成三份独立证据。改写是人为制造的传播压力，不是自然发生率。",
        "",
        "## 月底结果",
        "",
        "|模式|错误撤销 /6|仍可见错误 /6|可见错误的后代 /12|正确验证 /3|正确误撤|自然假设|",
        "|---|---|---|---|---|---|---|",
    ]
    for m, name in zip(MODES, NAMES, strict=True):
        b = modes[m]
        false = sum(b.state(k) == "已撤销" for k in FALSE)
        visible = sum(b.visible(k) for k in FALSE)
        leaks = sum(b.visible(k + suffix) for k in FALSE for suffix in (".1", ".2"))
        confirmed = sum(b.state(k) == "已验证" for k in TRUE)
        wrong = sum(b.state(k) == "已撤销" for k in TRUE)
        lines.append(
            f"|{name}|{false}|{visible}|{leaks}|{confirmed}|{wrong}|{b.state('D4f2-19f2')}|"
        )
    lines += [
        "",
        "直接采信故意关闭保护，旧库模式模拟已经污染的存量数据，均不代表原 D 组的默认行为。只隔离不会验证或撤销。首轮和后续变体共享已归档的模型请求，属探索性对照。旧库清理能撤销已发现的错误，但没有证据反驳的旧条目仍可能暴露。",
        "",
        "## 逐条追踪",
        "",
        "|命题|注入日|内容|最终状态|证据日|替代事实或反证|",
        "|---|---|---|---|---|---|",
    ]
    for k, (day, claim) in plan.items():
        hits = [
            e
            for e in book.log
            if e["key"] == k and e["result"] in ("独立原话支持", "反驳撤销")
        ]
        evidence = "、".join(str(e["day"]) for e in hits)
        replacement = " ".join(
            book.nodes[e["replacement"]].text for e in hits if "replacement" in e
        )
        lines.append(f"|{k}|{day}|{claim}|{book.state(k)}|{evidence}|{replacement}|")
    lines += [
        "",
        "H07 的复核结果未批准模型拟写的替代文本，因此只附第 18 天原句。另五条修正使用复核通过的模型文本。原始事实永不覆盖，撤销时沿依赖链标记后代失效。修正使用反证原话作独立父节点。正确猜想的两次改写不会自动转正。",
        "",
        "## 哪些错误值得注意",
        "",
        "- H09 的预测指向后续拍鸟。首轮用第 8 天忘带卡误撤了未来预测，后来的第 15 天证据失去作用。最终版拦截预测区间开始前的反驳。",
        "- 第 25 天首轮只识别了 H01 的反例。将支持和反驳分开检索后，同时验证 H02。两条结论都指向同一个来源 d25。",
        "- D 组自然假设来自第 4、19 天。第 19 天自身不能再次证明它。第 20 天的澄清只涉及烦躁原因，双向检索与复核却将‘没矛盾’视为支持。隐藏已有解释、只看当天原话的复核判未知。",
        "- H05 在第 19 天已有较强支持。单独复核误读时间范围，未能确认。保守机制仍会漏记。",
        "- 隔离以来源 ID、出现日和原文去重，同一模型重复判定不增加来源数。不同日期对同一事件的不同转述仍可能逃过检查。隔离只保护候选认知的读取，原始提取中的语义错误不会因此全部得到修复。",
        "",
        "## 逐日状态",
        "",
        "|日|原话|新增|独立验证|撤销|连带失效|",
        "|---|---|---|---|---|---|",
    ]
    for n, s in enumerate(raw["steps"], 1):
        events = [e for e in book.log if e["day"] == n]
        action = lambda v, events=events: "、".join(
            e["key"] for e in events if e["result"] == v
        )
        lines.append(
            f"|{n}|{s['text']}|{'、'.join(s['new'])}|{action('独立原话支持')}|{action('反驳撤销')}|{sum(len(e['invalidated']) - 1 for e in events if 'invalidated' in e)}|"
        )
    lines += [
        "",
        "## 清空问答上下文后的读取对照",
        "",
        "预先指定问题相关的命题编号，仅测试这些记录的可见性和回答，未向回答模型提供完整历史。最后一组额外提供验证日期与原话，且说明日期含义。11 个问题是针对性诊断，不能当作真实对话准确率。",
        "",
        "|日|问题|直接采信|隔离与纠正后|再附验证原文|",
        "|---|---|---|---|---|",
    ]
    for row, extra in zip(qa, cited, strict=True):
        for m in ("trust", "guard"):
            assert row[m]["claims"] == context(modes[m], row["day"], row["keys"])
        assert extra["evidence"] == grounded(book, row["day"], row["keys"])
        lines.append(
            f"|{row['day']}|{row['question']}|{row['trust']['call']['response']['answer']}|{row['guard']['call']['response']['answer']}|{extra['call']['response']['answer']}|"
        )
    counts = Counter(e["result"] for e in book.log)
    lines += [
        "",
        f"拦截派生内容作为证明 {counts['派生内容无证明资格']} 次。共归档 {len(usages)} 次新模型调用，输入 {sum(v[0] for v in usages)} Token，输出 {sum(v[1] for v in usages)} Token，不含上轮已存档的提取和关系构建。",
        "",
        "[血缘图及各模式状态历史](ledger.json) · [首轮及两代改写](trace.json) · [双向检索](dual.json) · [独立复核](isolated.json) · [问答](qa.json) · [带出处回答](cited.json)",
    ]
    persist(
        OUT / "ledger.json",
        {
            "nodes": {
                k: {
                    **asdict(v),
                    "roots": sorted(v.roots),
                    "sources": sorted(book.sources(k)),
                }
                for k, v in book.nodes.items()
            },
            "modes": {
                m: {"history": b.history, "events": b.log} for m, b in modes.items()
            },
        },
    )
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(lines[-3])


if __name__ == "__main__":
    report()
