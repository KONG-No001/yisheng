"""Offline comparison. Frozen judgments are never used as new model inputs."""

import json
from collections import Counter

if __package__:
    from .stage11_rules import OUT, TRACE, apply, base
else:
    from stage11_rules import OUT, TRACE, apply, base


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def replay(path):
    data = read(path)
    steps = data["steps"]
    assert [s["text"] for s in steps] == base.days()
    book = {}
    patched = {}
    model = Counter()
    accepted = Counter()
    improved = Counter()
    events = []
    daily = []
    calls = []
    for n, s in enumerate(steps, 1):
        old = len(book)
        decisions = apply(book, n, s, counts=data.get("counts", False))
        if "decisions" in s:
            assert decisions == s["decisions"]
        extra = apply(patched, n, s)
        calls.extend([s["writer"], s["support"], s["against"], *s["screens"].values()])
        retained = []
        rejected = []
        for k, d in decisions.items():
            r = s["reviews"][k]
            calls.extend(r.values())
            raw = r["judge"]["response"]
            model[d["model"]] += 1
            accepted[d["final"]] += 1
            improved[extra[k]["final"]] += 1
            if d["final"] != "证据不足":
                retained.append(k + d["final"])
            if d["model"] != d["final"]:
                rejected.append(k + d["model"])
            if raw["action"] != "证据不足":
                events.append(
                    {
                        "day": n,
                        "key": k,
                        "claim": book[k]["claim"],
                        "start": book[k]["day"],
                        "quote": raw["quote"],
                        "initial": raw["action"],
                        **d,
                        "patched": extra[k],
                    }
                )
        daily.append(
            f"|{n}|{s['text']}|{len(book) - old}|{len(decisions)}|{'、'.join(rejected)}|{'、'.join(retained)}|"
        )
    states = Counter(x["status"] for x in book.values() if x["kind"] == "猜想")
    usage = [sum(c["usage"][i] for c in calls) for i in (0, 1)]
    print(
        path.parent.name,
        len(book),
        states,
        model,
        accepted,
        improved,
        len(calls),
        usage,
    )
    return {
        "events": events,
        "stats": [model, accepted, improved],
        "daily": daily,
        "states": states,
        "usage": usage,
        "calls": len(calls),
        "nodes": len(book),
    }


def report():
    assert len(base.days()) == 30 and base.days() == [
        x[1] for x in read(OUT.parents[1] / "stage8/inputs.json")[:30]
    ]
    old = replay(base.TRACE)
    new = replay(TRACE)
    audit = {
        (r["day"], r["key"]): r["result"]["response"]["ok"]
        for r in read(base.OUT / "audit.json")["trace"]
    }
    paired = Counter()
    for row in old["events"]:
        if row["model"] != "证据不足":
            paired[audit[row["day"], row["key"]], row["final"] != "证据不足"] += 1
    assert sum(paired.values()) == len(audit)
    lines = [
        "# 第十一阶段 · 确定性约束能减少误判吗？",
        "",
        "模型为 DeepSeek V4 Flash。读取同一份 [30 天原话](../../month.py)，从空库按日写入。先运行原有双向检索、逐项审查和独立复核，再由[程序](../../../yisheng/scope_rules.py)检查主体、时间、条件和量词，未通过则保留原状态。模型仍负责从中文提取字段，规则只否决，不能补漏或发明关系。",
        "",
        "## 两种对照",
        "",
        "第一组固定[上轮纯模型输出](../scope/trace.json)，离线比较同一批候选。第二组是[本次独立实跑](trace.json)，采用原提示和模型，程序干预会影响下一日。表中‘程序前’指同次运行每一步写入前的模型裁定，不能当成独立的无约束运行。最后一行是发现漏判后额外检查数量词的离线重放，未重新调用模型。",
        "",
        "|样本|审查次数|证实|否定|限定|演变|实质裁定|证据不足|",
        "|---|---|---|---|---|---|---|---|",
    ]
    for label, stat in [
        ("旧档 · 纯模型", old["stats"][0]),
        ("旧档 · 加程序", old["stats"][1]),
        ("空库 · 程序前", new["stats"][0]),
        ("空库 · 实际写入", new["stats"][1]),
        ("空库 · 事后加数量检查", new["stats"][2]),
    ]:
        lines.append(
            f"|{label}|{sum(stat.values())}|{stat['证实']}|{stat['否定']}|{stat['限定']}|{stat['演变']}|{sum(stat.values()) - stat['证据不足']}|{stat['证据不足']}|"
        )
    lines += [
        "",
        "同一认知可以复审多次，上表包括事实和猜想。下表按月末节点统计。",
        "",
        "|样本|总节点|猜想|待确认|模型调用|输入 Token|输出 Token|",
        "|---|---|---|---|---|---|---|",
    ]
    for label, d in [("旧档加规则", old), ("空库实跑", new)]:
        lines.append(
            f"|{label}|{d['nodes']}|{sum(d['states'].values())}|{d['states']['待确认']}|{d['calls']}|{d['usage'][0]}|{d['usage'][1]}|"
        )
    lines += [
        "",
        "旧档调用量来自原实验。离线重放不消耗模型 Token。两次调用量不同主要受提取和检索数量影响。",
        "",
        "## 对照上轮事后复核",
        "",
        "[上轮独立范围核验](../scope/audit.json)也是同一模型，只用作参照。规则开发时已看到旧样本，结果不能当作盲测准确率。",
        "",
        "|上轮复核|程序保留|程序拦截|",
        "|---|---|---|",
        f"|通过|{paired[True, True]}|{paired[True, False]}|",
        f"|未通过|{paired[False, True]}|{paired[False, False]}|",
        "",
        "## 个案复核",
        "",
        "- 旧档第 19 天 S6 把两次不同日期的‘今晚’连成演变。程序拒绝跨日合并，仍保留两次各自的需求。新跑第 19 天未检索到第 2 天的这个候选，不能算程序再次纠正。",
        "- 两轮都保留了第 18 天小林换班、第 25 天家人知情。第 20 天澄清了烦躁原因，旧档 S10 和 S51 只记录改方案事件，程序仍允许给它们加原因限定，与上轮核验有分歧。",
        "- 旧档第 27 天 S60 初判否定，独立模型复核已否决。程序同样发现条件与谓词未覆盖，不能重复算作新增拦截。新跑 S58 保留了‘总’，仍待确认。",
        "- 新跑第 20 天 S9 的‘改了三遍又换回第一版’被‘改方案那几次’错误证实。事后追加次数和序号的逐字覆盖检查，拦下这一次。中文数字和阿拉伯数字未做等值归一。",
        "- 旧档十次证实全部被挡。部分计划被标为本日，严格的时间检查也可能漏掉后来兑现的计划。建议将意向发生日和计划兑现窗口拆开。",
        "",
        "主体按引文匹配当日事实中的主体，缺失时仅有限识别第一人称。时间检查使用相对日期、持续词、变化词和回指词。条件依赖规范化字面匹配。量词检查区分全称、存在和单次，按谓词及否定词筛反例。别名、隐含条件、复杂否定和事件同一性仍可能误判。没有观察到成功写入的否定。",
        "",
        "## 本次逐日生长",
        "",
        "|日|原话|新增|复审|程序拦截|实际通过|",
        "|---|---|---|---|---|---|",
        *new["daily"],
    ]
    for label, d in [("旧档固定候选", old), ("本次空库回放", new)]:
        lines += [
            "",
            f"## {label}逐条对照",
            "",
            "仅列模型初判有操作的项目。纯模型列已含原独立复核。编号只在当轮有效。",
            "",
            "|日|原日及编号|旧命题|新证据|初判|纯模型|加约束|约束原因（含事后数量检查）|",
            "|---|---|---|---|---|---|---|---|",
        ]
        for e in d["events"]:
            lines.append(
                f"|{e['day']}|{e['start']} / {e['key']}|{e['claim']}|{e['quote']}|{e['initial']}|{e['model']}|{e['final']}|{'、'.join(e['patched']['errors'])}|"
            )
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report()
