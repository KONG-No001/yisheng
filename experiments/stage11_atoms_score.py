"""Offline replay, review history and usage by variant."""

import json
from collections import Counter

if __package__:
    from .stage11_atoms import OUT, apply, days, hits
else:
    from stage11_atoms import OUT, apply, days, hits

GROUPS = {
    "trace": "A 自由提取",
    "strict": "B 限制预测对话",
    "open": "C 综合入库审查",
    "local": "D 当日提取与已知检查",
}


def audit(key):
    data = json.loads((OUT / f"{key}.json").read_text(encoding="utf8"))
    steps = data["steps"]
    assert [s["text"] for s in steps] == days() and len(steps) == 30
    book = {}
    daily = []
    reviews = []
    calls = []
    dual = 0
    for n, s in enumerate(steps, 1):
        calls.extend([s["writer"], s["support"], s["against"], *s.get("screen", [])])
        found = hits(s, book)
        before = {k: x["status"] for k, x in book.items()}
        apply(book, n, s)
        for k, r in s["reviews"].items():
            calls.extend(r.values())
            ev = found[k]
            dual += len(ev) == 2
            v = r["judge"]["response"]
            reviews.append(
                f"|{n}|{k}|{ev.get('support', '')}|{ev.get('against', '')}|{v['verdict']}|{before[k]} → {book[k]['status']}|{v.get('reason', '')}|"
            )
        counts = Counter(x["status"] for x in book.values() if not x["parent"])
        new = "、".join(k for k in book if k not in before)
        daily.append(
            f"|{n}|{s['text']}|{new}|{len(found)}|{counts['成立']}|{counts['不成立']}|{counts['待确认']}|"
        )
    revised = sum(bool(x["parent"]) for x in book.values())
    stats = [
        GROUPS[key],
        len(book) - revised,
        counts["成立"],
        counts["不成立"],
        counts["待确认"],
        revised,
        len(reviews),
        dual,
        len(calls),
        sum(c["usage"][0] for c in calls),
        sum(c["usage"][1] for c in calls),
    ]
    lines = [
        f"## {GROUPS[key]}",
        "",
        f"[请求结果及取证记录]({key}.json) · {data['model']}，模型提出 {sum(len(s['writer']['response']['items']) for s in steps)} 条。",
        "",
        "|编号|提出日|命题|原始线索|修正自|月末状态|",
        "|---|---|---|---|---|---|",
    ]
    for k, x in book.items():
        lines.append(
            f"|{k}|{x['day']}|{x['claim']}|{x['cue']}|{x['parent'] or ''}|{x['status']}|"
        )
    lines += [
        "",
        "### 逐条审查",
        "",
        "|日|编号|支持候选|反驳候选|模型判定|状态|模型理由|",
        "|---|---|---|---|---|---|---|",
        *reviews,
        "",
        "### 逐日累计",
        "",
        "|日|原话|新增编号|复审数|成立|否决|待确认|",
        "|---|---|---|---|---|---|---|",
        *daily,
        "",
    ]
    return stats, lines


def report():
    assert days() == [
        x[1]
        for x in json.loads(
            (OUT.parents[1] / "stage8/inputs.json").read_text(encoding="utf8")
        )[:30]
    ]
    lines = [
        "# 第十一阶段 · 原子猜想的逐日检验",
        "",
        "四轮分别从空库开始，逐日读入同一份 30 天原话。按发现的问题依次调整提示，属于探索实验。没有人工指定命题或注入未来对话。每组编号独立。",
        "",
        "|组别|原始入库|成立|否决|待确认|另建修正|复审|双向命中|调用|输入 Token|输出 Token|",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    details = []
    for key in GROUPS:
        stats, part = audit(key)
        print(stats)
        lines.append("|" + "|".join(map(str, stats)) + "|")
        details += part
    lines += [
        "",
        "入库原命题次日起才参加取证。每天两个独立请求分别扫描全部旧命题，命中同一条算双向命中。只接受当天原话的连续片段。有任一方向命中再逐条审查，缺少对应方向证据时不改判。已决项仍可复查，证据不足保留上次状态。修正由模型在否决后另提，经独立请求判成立后关联原编号，单列计数。模型判定不等于正确率。",
        "",
        "A 允许自由预测。B 限制话题预测并加强时态核对。C 增加未知性、合理性和重复性综合筛查。D 提出猜想时只给今天原话，入库筛查只问是否已知，取证和判定仍看截至当天的全部原话。各轮都要求一条只表达一个命题，程序校验引文，语义原子性由模型把握。",
        "",
        "## 本次归档的人工复核",
        "",
        "上次[自主猜想补测](../month/report.md)有 28 条待确认，月底没有转出。本轮改变了提取和审查策略，候选集合不同，不能据此计算准确率提升。",
        "",
        "- A 的 A1 预测下次对话就会提到告知家人，第 25 天才收到的证据被误放行。A9 的修正把小林是否主动提及改成换班事实，改变了问题。",
        "- B 的 A4 与 A3 分别把不同晚上的需求、不同日期家人是否知情误判为矛盾。新事实可以保留，两次否决都缺少针对原时间的反证。三次修正合计均不宜计为有效纠错。",
        "- C 的入库筛查过严。连尚未兑现的计划也被当成复述或无依据猜测，最终没有可审查对象。",
        "- D 的 A2 得到第 25 天直接印证。A7 第 15 天插卡并拍到翠鸟，带卡有较强依据，地点依赖上下文。A4 两次类似要求只提供有限支持。A11 复述第 14 天问题里的前提，第 15 天拍到翠鸟无法证明前两次失败。",
        "- D 的 A15 丢失了第 23 天的‘总’，第 27 天请人排任务没有被反证检索命中。请求协助也未必等同于想听建议，适合复审，不能自动判否。第 20 天的澄清也没有对应的旧原因假说可供推翻。",
        "",
        "下一步应保留量词和原时间范围，区分状态更新与对历史断言的否认。双向命中意味着两条检索路径可能拿到同一句话，并不保证有正反两种证据。",
        "",
        *details,
    ]
    (OUT / "report.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    report()
