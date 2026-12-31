"""Replay archived outputs without invoking a model."""

import json
from collections import Counter

if __package__:
    from .stage11_atoms import apply as old_apply
    from .stage11_scope_audit import OUT, apply, cases, days, outcome
else:
    from stage11_atoms import apply as old_apply
    from stage11_scope_audit import OUT, apply, cases, days, outcome


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def usage(calls):
    return f"{len(calls)} 次请求，输入 {sum(x['usage'][0] for x in calls)} Token，输出 {sum(x['usage'][1] for x in calls)} Token"


def detail(name, checks, baseline):
    data = read(OUT / f"{name}.json")
    steps = data["steps"]
    assert [s["text"] for s in steps] == days()
    audit = {}
    for (n, k, ctx), row in zip(cases(steps), checks, strict=True):
        assert (n, k) == (row["day"], row["key"])
        audit[n, k] = row["result"]["response"]
    book = {}
    counts = Counter()
    passed = Counter()
    reviews = []
    daily = []
    calls = []
    for n, s in enumerate(steps, 1):
        before = len(book)
        apply(book, n, s)
        calls.extend([s["support"], s["against"]])
        if name == "trace":
            calls.extend([s["writer"], *s["screens"].values()])
        elif "annotation" in s["writer"]:
            calls.append(s["writer"]["annotation"])
        changes = []
        for k, r in s["reviews"].items():
            calls.extend(r.values())
            a = outcome(r, s["text"])
            raw = r["judge"]["response"]
            counts[a] += 1
            extra = audit.get((n, k))
            if extra and extra["ok"] is True:
                passed[a] += 1
            if a != "证据不足":
                changes.append(k + a)
            explanation = raw["reason"]
            if "check" in r:
                explanation += "。复核：" + r["check"]["response"]["reason"]
            note = (
                ("通过" if extra["ok"] else "拦截") + "，" + extra["reason"]
                if extra
                else ""
            )
            reviews.append(
                f"|{n}|{k}|{raw['action']}|{a}|{raw['quote']}|{raw['updated']}|{explanation}|{note}|"
            )
        daily.append(
            f"|{n}|{s['text']}|{len(book) - before}|{len(s['reviews'])}|{'、'.join(changes)}|"
        )
    hypotheses = Counter(x["status"] for x in book.values() if x["kind"] == "猜想")
    print(name, counts, passed, hypotheses, usage(calls))
    if name == "paired":
        assert [(x["day"], x["claim"], x["cue"]) for x in book.values()] == [
            (x["day"], x["claim"], x["cue"]) for x in baseline.values()
        ]
    title = "从空库自主提取" if name == "trace" else "固定 D 组原猜想的配对回放"
    lines = [
        f"## {title}",
        "",
        f"[原始记录]({name}.json) · {data['model']} · {usage(calls)}。配对回放不重复计算旧 D 组提取费用。",
        "",
        "|裁定|逐日回放次数|事后范围核验通过|",
        "|---|---|---|",
    ]
    for a in ("证实", "否定", "限定", "演变", "证据不足"):
        retained = passed[a] if a != "证据不足" else "未送审"
        lines.append(f"|{a}|{counts[a]}|{retained}|")
    lines += [
        "",
        "### 每日新增和变化",
        "",
        "|日|原话|新增|复审|非空裁定|",
        "|---|---|---|---|---|",
        *daily,
        "",
        "### 原始命题与月末状态",
        "",
        "编号只在本组有效。完整保留原命题，变化按发生日追加。配对列为上次 D 组月底的原判断。",
        "",
        "|编号|日|类型|主体|条件|量词|时间|原命题|月末|配对原判|",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for k, x in book.items():
        old = baseline["A" + k[1:]]["status"] if name == "paired" else ""
        lines.append(
            "|"
            + k
            + "|"
            + "|".join(
                str(x[f])
                for f in (
                    "day",
                    "kind",
                    "subject",
                    "condition",
                    "quantifier",
                    "time",
                    "claim",
                    "status",
                )
            )
            + "|"
            + old
            + "|"
        )
    lines += [
        "",
        "### 逐条审查与反例",
        "",
        "拟更新只在裁定通过后记录。追加核验不回写。",
        "",
        "|日|编号|初判|裁定|引文|拟更新|理由|事后核验|",
        "|---|---|---|---|---|---|---|---|",
        *reviews,
        "",
    ]
    return lines


def report():
    assert len(days()) == 30 and days() == [
        x[1] for x in read(OUT.parents[1] / "stage8/inputs.json")[:30]
    ]
    baseline = {}
    for n, s in enumerate(read(OUT.parent / "atoms/local.json")["steps"], 1):
        old_apply(baseline, n, s)
    audit = read(OUT / "audit.json")
    lines = [
        "# 第十一阶段 · 条件、量词和时间范围",
        "",
        "## 核心结果",
        "",
        "|回放|原述事实|猜想|证实|否定|限定|演变|待确认|",
        "|---|---|---|---|---|---|---|---|",
        "|上次 D 组|未单列|20|4|0|0|0|16|",
        "|新提取|67|8|1|0|1|0|6|",
        "|固定 D 组猜想|0|20|3|0|2|1|14|",
        "",
        "上表只按猜想的月末状态计数。后文审查次数还包括事实和同一命题的多次裁定。新提取只给当天原话，已知检查沿用 D 组。配对回放从空库逐日读取[原 D 组](../atoms/report.md)当日产生的 20 条猜想，补全范围，不读取其后续判定。两个实验均用当日原话和此前记录进行双向检索，逐条审查。已否定、限定或演变的原项退出检索，更新记录保留在历史中。",
        "",
        "## 个案复核",
        "",
        "- 第 18 天 S16 夜班转白班、第 25 天 S3 家人从不知情到知情，判为演变，保留了原先状态。S3 把决定与告知混在一项，只有知情状态改变。",
        "- 第 20 天 S13 和 S52 被限定到目标变动引发的烦躁。模型在 S13 中将‘别都理解成累’扩展成排除疲惫，措辞仍偏强。第 4 天与第 19 天的方案经历都不能据此删除。",
        "- 第 23 天 S60 保留了‘总’。第 27 天初判否定，复核认为请求排任务与听建议并不等价，保留待确认。两轮均未观察到可靠的否定。",
        "- S6 把不同日期的‘今晚’误连为演变。S14 把别日的倾诉当成对原日意愿的证实。配对 S5 将换班认作夜班条件下行为规律的演变，超出证据范围。",
        "",
        "## 事后诊断",
        "",
        "发现误判后，将提出日和证据日的相对时间改成明确日号，另用更严格的提示，仅看两端原话和命题范围，对所有非空裁定复核。未重新运行检索，未回写图，也不能把差异单独归因于时间格式。额外"
        + usage([r["result"] for name in ("trace", "paired") for r in audit[name]])
        + "。详见[核验原文](audit.json)。",
        "",
        "新提取 19 次非空裁定通过 4 次，涉及两次状态变化和两次原因限定。S6 的误连被拦下。配对 6 次通过 1 次，仅保留家人获知决定。第 15 天插卡的证据因未明说地点被拦，存在漏判风险。以上都是同一模型的判断，不是准确率。样本只有一个月，尚不能推断长期效果。",
        "",
    ]
    for name in ("trace", "paired"):
        lines += detail(name, audit[name], baseline)
    (OUT / "report.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    report()
