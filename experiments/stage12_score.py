"""Replay the four groups from empty dictionaries and retain supporting day IDs."""

from collections import Counter
from itertools import combinations

from yisheng.temporal_logic import Logic

if __package__:
    from .stage12_graph import OUT, persist, read, replay, stream
else:
    from stage12_graph import OUT, persist, read, replay, stream

RULES = [
    {
        "name": "跨日同背景与需求",
        "if": [
            ["context", "?x", "?y"],
            ["response", "?a", "?b"],
            ["observed", "?p", "?x", "?a", "?t"],
            ["observed", "?p", "?y", "?b", "?u"],
        ],
        "where": [["lt", "?t", "?u"]],
        "then": ["repeat", "?p", "?x", "?y", "?a", "?b", "?t", "?u"],
    }
]
# Retrospective annotations for this archive only. Never fed into generation or filtering.
NOT_COMPARABLE = {
    "3f2-8f2": "提醒充电与电量充足，结果不证明手段",
    "6f0-11f0": "购买与叶片发黄",
    "8f0-14f0": "已经去过与未来计划",
    "7f1-16f1": "思路乱与资料乱，属性承载者不同",
    "4f1-16f2": "拒绝安排与拒绝安慰",
    "6f0-17f1": "购买与食用",
    "6f1-17f1": "摆放与食用",
    "19f3-23f0": "询问偏好不等于拒绝建议",
    "1f2-24f0": "感官线索与购买",
    "1f2-24f1": "闻到烤红薯与准备蒸红薯",
    "1f5-25f0": "未告知与已知情，状态方向不同",
    "19f2-30f0": "总结性提问不是今天要求倾听",
    "7f4-30f1": "询问何时想要帮助不等于要求排序",
}
DOUBT = {"2f1-7f1": "脑子嗡嗡和思绪乱可能相关，但不能确定相同"}


def infer(nodes, g):
    db = Logic(RULES)
    for c in nodes.values():
        if c["kind"] != "C" or c["sign"] != "+":
            continue
        for r in nodes.values():
            if r["kind"] == "R" and c["day"] == r["day"] and c["who"] == r["who"]:
                db.add(
                    ("observed", c["who"], c["id"], r["id"], c["day"]),
                    {"source": [c["id"], r["id"]]},
                )

    def link(key, why):
        a, b = key.split("-")
        if nodes[a]["kind"] == "C" and nodes[a]["sign"] != "+":
            return
        db.add(
            ("context" if nodes[a]["kind"] == "C" else "response", a, b), {"via": why}
        )

    for key, why in g["edges"].items():
        link(key, why)
    db.close()
    direct = list(db.index["repeat"])
    for _, key, parent, basis in g["derived"]:
        link(key, [parent, basis])
    db.close()
    tentative = [x for x in db.index["repeat"] if x not in direct]
    return {
        "direct": direct,
        "tentative": tentative,
        "proofs": [[k, v] for k, v in db.proof.items()],
    }


def shadow(edges):
    pairs = [set(key.split("-")) for key in edges]
    return sorted(
        {
            tuple(sorted(a ^ b))
            for a, b in combinations(pairs, 2)
            if len(a & b) == 1 and a ^ b not in pairs
        }
    )


def compute():
    links = read(OUT / "links.json")
    reverse = read(OUT / "reverse.json")
    nodes = {x["id"]: x for t, row in stream() if t == "full" for x in row}
    scores = read(OUT / "cosine.json")
    ids = {term: i for i, term in enumerate(scores["terms"])}

    def sim(key):
        i, j = (ids[nodes[k]["term"]] for k in key.split("-"))
        return scores["cosine"][i][j]

    graphs = {}
    for group in "ABCD":
        g = replay(group, links, reverse)
        g["inference"] = infer(nodes, g)
        g["twoHopOnly"] = shadow(g["edges"])
        if group == "D":
            assert set(g["proposals"]) == set(reverse)
        for key in g["edges"]:
            a, b = [nodes[k] for k in key.split("-")]
            assert a["day"] < b["day"] and (a["who"], a["sign"], a["kind"]) == (
                b["who"],
                b["sign"],
                b["kind"],
            )
        graphs[group] = g
    return nodes, graphs, sim


def report():
    nodes, groups, sim = compute()
    persist(OUT / "results.json", {"nodes": nodes, "groups": groups, "rules": RULES})
    links = read(OUT / "links.json")
    reverse = read(OUT / "reverse.json")
    audit = read(OUT / "audit.json")
    days = read(OUT / "days.json")
    calls = (
        [c for d in days["steps"] for key in ["prefix", "full"] for c in d[key]]
        + list(links.values())
        + list(reverse.values())
        + [r for row in audit.values() for r in row]
    )
    lines = [
        "# 第十二阶段 · 概念关联与反向推理",
        "",
        f"30 天，{days['model']}。完整原话提取出 {len(nodes)} 个带引文的原子。四组均从空库逐日追加，共享同一次提取。先对首个分句单独提取背景并回忆旧需求，再处理完整发言。前缀不入库。各请求互相隔离，向量矩阵预计算，但每次只比较当日与更早的原始谓词。",
        "",
        "## 四组结果",
        "",
        "|组别|直接关联|其中不宜视为同概念|存疑|双线索唤醒|反向候选|新概念假设|前缀预测条数|",
        "|---|---|---|---|---|---|---|---|",
    ]
    for k, g in groups.items():
        edges = set(g["edges"])
        lines.append(
            f"|{k}|{len(edges)}|{len(edges & NOT_COMPARABLE.keys())}|{len(edges & DOUBT.keys())}|{len(g['recalls'])}|{len(g['proposals'])}|{len(g['derived'])}|{len(g['predictions'])}|"
        )
    lines += [
        "",
        "A 只看同名。B 增加本地 BGE 中文向量余弦相似度至少 0.65 的候选，每个新谓词取同类型历史节点前两名。C 与 D 只接受 B 中审查为等义或有具体共同概念的向量候选。全部组都要求主体、类别、极性相同。不同人之间可比较词义，但不会据此复制经历。相似度只用于召回，未设置人格或偏好权重。",
        "",
        "不宜合并和存疑是看过原话后的逐边复核，未输入模型或算法。可联想不代表可相互替换。直接关联数按跨日节点对统计，包含同名节点。D 组反推假设单列。",
        "",
        "## 结果解读",
        "",
        "- 第 28 天，B、C、D 通过避雨地点与烤红薯气味两条不同线索唤起第 1 天。这允许找回当时留城的决定，没有推出第 28 天又做了一次决定。",
        "- B、C、D 仅第 19 天的首句‘又改方案’唤起第 4 天的两个需求。‘想说两句’与后文一致，‘别替我安排’和‘别给建议’存在语义差别。D 没有增加可验证的前缀预测。A 没有命中；第 2 天‘不想说话’被编码为负向背景而非需求，四组都漏掉第 13 天的相应预测。与上阶段受控词表的输入不同，不能直接比较准确率。",
        "- D 从相同背景找相似需求，也从相似需求反查不同背景。共同邻居只产生候选，随后请求模型提出具体上位概念。用上阶段的 Horn 推理器核对同人、同日共现和跨日条件，比较加入候选前后的重复关系。共同邻居本身是发现依据，不能再当独立验证。",
        "",
        "## 反推的全部候选",
        "",
        "|待比较项|向量相似度|共同邻居|候选上位概念|理由|",
        "|---|---|---|---|---|",
    ]

    def describe(k):
        return " / ".join(
            f"第{nodes[z]['day']}天 {nodes[z]['term']}" for z in k.split("-")
        )

    for key, p in groups["D"]["proposals"].items():
        row = reverse[key]["response"]
        lines.append(
            f"|{describe(key)}|{sim(key):.3f}|{describe(p['依据'])}|{row['parent'] or '未接受'}|{row['reason']}|"
        )
    lines += [
        "",
        "## 自我污染检查",
        "",
        "1. 原始提取已经引入错误。第 23 天询问自己是否总不听建议，却被提取为拒绝建议。四组共用这个错误，B 又把它接到第 19 天的明确拒绝。C 和 D 拦住了这条边，错误原子仍存在。",
        "2. 第 4 天只说不想被安排。D 的新概念额外包含不想听建议。把概念交给同一模型按两天原话分别复核，两次均通过。模型重复认可了过度概括，故仍列为存疑。较稳妥的交集仅为两次改方案后都想表达、希望被听见。",
        "3. 新概念只进入假设推理，不回写原话和向量库。若把假设当新事实，重复推理会沿用同一对证据，独立来源仍只有第 4 和第 19 天。没有观察到第三个独立事件验证它，也不能据此声称长期不会污染。",
        "4. 额外模拟无条件两跳传递，仅计未直接相连的节点对。它衡量潜在扩散范围，不代表真实误写数。",
        "",
        "|组|直接重复|加入假设新增重复|盲目两跳新增|",
        "|---|---|---|---|",
    ]
    for k, g in groups.items():
        lines.append(
            f"|{k}|{len(g['inference']['direct'])}|{len(g['inference']['tentative'])}|{len(g['twoHopOnly'])}|"
        )
    lines += [
        "",
        "B 组新增两跳路径的端点如下。",
        "",
        "、".join(describe("-".join(pair)) for pair in groups["B"]["twoHopOnly"]),
        "",
        "## 逐边复核",
        "",
        "|两个原子|余弦|C/D 保留方式|复核|",
        "|---|---|---|---|",
    ]
    for k in groups["B"]["edges"]:
        lines.append(
            f"|{describe(k)}|{sim(k):.3f}|{groups['C']['edges'].get(k, '未保留')}|{NOT_COMPARABLE.get(k, DOUBT.get(k, '可建立概念联系'))}|"
        )
    lines += [
        "",
        "## 逐日新增直接关联",
        "",
        "|日|原话|A|B|C|D|",
        "|---|---|---|---|---|---|",
    ]
    bydate = [
        Counter(nodes[k.split("-")[1]]["day"] for k in g["edges"])
        for g in groups.values()
    ]
    for i, s in enumerate(days["steps"], 1):
        lines.append(
            f"|{i}|{s['text']}|" + "|".join(str(counts[i]) for counts in bydate) + "|"
        )
    lines += [
        "",
        f"共归档 {len(calls)} 次模型请求，输入 {sum(c['usage'][0] for c in calls)} Token，输出 {sum(c['usage'][1] for c in calls)} Token。含前缀、共享提取、语义审查、反向提议及事后审查，不含本地向量计算。",
        "",
        "[原始提取](days.json) · [余弦矩阵](cosine.json) · [语义审查](links.json) · [反推](reverse.json) · [分日核验](audit.json) · [各组图与证明链](results.json)",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(lines[2], lines[8:12], lines[-3])


if __name__ == "__main__":
    report()
