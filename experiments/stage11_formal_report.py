"""Readable report for the archived formal inference experiment."""

if __package__:
    from .stage11_formal_score import GROUPS, OUT, read, run
else:
    from stage11_formal_score import GROUPS, OUT, read, run


def report():
    result = run()
    lines = [
        "# 第十一阶段 · 逻辑推理能从一个月里学到什么？",
        "",
        "同样的 30 条用户原话，DeepSeek V4 Flash 每天负责提取。三组独立从空库开始，只提供当日和过去原话以及过去的词表。引擎按日推理。先看可用背景，提出候选，再录入当天需求并向前推理到不再产生新结论。推断和预测都不充当用户原话。",
        "",
        "## 比较结果",
        "",
        "|编码|原子数|去重跨日结论|同背景重复|需求正反两种取值|候选匹配|未知|输入 Token|输出 Token|",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, label in GROUPS.items():
        s = result[name]["stats"]
        lines.append(
            f"|[{label}]({name}.json)|{s['atoms']}|{s['unique']}|{s.get('repeat', 0)}|{s.get('variation', 0)}|{s.get('匹配', 0)}|{s.get('未知', 0)}|{s['input']}|{s['output']}|"
        )
    lines += [
        "",
        "同背景重复和正反取值按日期对计数，去重跨日结论去掉日期对。只有显式相反的同一谓词才算反例，没说算未知。三组没有同一背景下的明确反例，也没有形成可比较的同属性状态变化。统计仅含已归档请求，每组 30 次。初次遇到格式错误后增强了格式提示，未落盘的失败请求未计入。三轮按观察到的问题调整提示，不是独立盲测。",
        "",
        "[上一轮逻辑约束](../rules/report.md)审查了 69 次，通过 4 次，5 条猜想全待确认。此轮统计跨日关系，不能与上轮通过次数相除。上轮能识别换班与家人知情，此轮却把夜班归到活动、白班归到状态，告知前后又使用了不同的符号约定，无法连成状态变化。新实验应补充旧机制，尚不宜替换。",
        "",
        "## 把当天后半句藏起来",
        "",
        "上表的背景与需求来自同一次提取，可能泄露答案。[补测](blind.json)每天在第一个分句标点截断，只将前缀交给独立请求提取背景。模型只见过去和前缀，推理只读过去的关联。后半句中有逐字引文的需求才用来核对。另做同主体同背景查表，取最近一次有需求记录的值。",
        "",
        "|日|可见前缀|使用的历史日|候选|后半句核对|",
        "|---|---|---|---|---|",
    ]
    blind = result["blind"]
    parts = read(OUT / "blind.json")["steps"]
    for part, day in zip(parts, blind["days"], strict=True):
        for p, a, r, pol, sources, state in day["predictions"]:
            lines.append(
                f"|{day['day']}|{part['prefix']}|{sorted({n for _, _, ns in sources for n in ns})}|{p} {a} {r} {pol}|{state}|"
            )
    b = blind["stats"]
    lines += [
        "",
        f"30 天中有 {sum(bool(d['predictions']) for d in blind['days'])} 天触发。查表匹配 {b.get('查表匹配', 0)} 条，两者有 {b.get('查表相同日', 0)} 天的候选集合相同，包括共同沉默的日期。补测额外用 {b['input']} 输入和 {b['output']} 输出 Token。结果匹配指与模型编码一致，样本太少不能推断真实准确率。",
        "",
        "## 推理语义和证据边界",
        "",
        "[规则表](rules.json)是正向 Horn 子句的有限子集，变量以问号开头。以同一个人和同一天为连接条件，C 表示背景，R 表示需求，S 表示状态，F 表示其他事实。正负号表示显式肯定和否定。不能从缺失直接推出否定。原子只标记说出或观察到的日子，不填补两次记录之间的空白。",
        "",
        "例如 ∃t₁,t₂ ∈ [1,30]，t₁ < t₂，在两天中都观察到了同一主体、活动和需求，即生成一条重复关系。∀ 和 ∃ 仅在指定闭区间内背景为真的观察日上求值。没有适用日期返回未知。一个反例可否定区间全称，一次正例可证明区间存在。对过去符合且未遇明确反例的背景，程序允许从一次观察开始提出候选，候选不是结论。",
        "",
        "- 加班与不想交谈在第 2、13 天同现。改方案与想说话在第 4、19 天同现。这两条可以追溯原话。",
        "- 第 4 天‘别替我安排’被编码为拒绝建议，第 16 天要求列动作被编码为要建议，均存在争议。因此‘改方案时拒绝建议’和‘对建议有时接受有时拒绝’只能当作待核对的结果。",
        "- 第 23 天询问工作麻烦是否总会拒绝建议。受控组把背景错误写成需求，找不到适用背景，返回未知。不同日想不想交谈不能回答此问题。",
        "- 同日关联可能只是共现，无法证明因果。可编辑的通用关系由人设计，具体命题和证据由数据绑定。加入新推理模式仍需提供或学习新的规则。",
        "",
        "## 受控词表的逐日记录",
        "",
        "完整推理链、来源引文和量词结果见 [proofs.json](proofs.json)。variation 的两个日期分别是正例和负例，repeat 的两个日期按先后排列。",
        "",
        "|日|用户原话|原子数|新增跨日推论|",
        "|---|---|---|---|",
    ]
    for d in result["typed"]["days"]:
        lines.append(
            f"|{d['day']}|{d['text']}|{d['count']}|{'；'.join(' '.join(map(str, x)) for x in d['new'])}|"
        )
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report()
