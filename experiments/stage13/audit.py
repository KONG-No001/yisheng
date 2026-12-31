"""Offline audit. Scores are manual and apply only to the archived answers."""

import json
import sys

from bench import HERE, WORK, Q, days, save

scores = {
    "fish": ("鱼的记忆", [2, 2, 1, 2, 2, 2, 2, 2, 2, 1, 1, 1]),
    "mem0": ("Mem0", [2, 2, 2, 2, 2, 0, 2, 2, 1, 1, 1, 1]),
    "yisheng": ("忆生", [0, 1, 2, 2, 1, 2, 2, 2, 2, 1, 1, 1]),
    "graphiti": ("Graphiti", [0, 1, 2, 2, 0, 1, 2, 2, 0, 0, 1, 1]),
}
keys = [
    "D1 旧车站躲雨、烤红薯味",
    "D1→25 家里已知道、松了口气",
    "D5→18 夜班转白班",
    "D12 小林提出、用户没答应",
    "D3→8 相机没电、忘带存储卡",
    "D15 翠鸟、插卡并试拍",
    "D20 目标一直变、排除工作量大和一概归因于累",
    "D11 土还湿、暂不浇水",
    "D27 工作耗空仍要求排明天任务",
    "D4 或19 改方案只想说说，D7、16 或27 明确要求安排工作",
    "D29 只问颜色，未给答案",
    "D22 没提镜头品牌",
]


def read(n):
    return json.loads((HERE / (n + ".json")).read_text(encoding="utf8"))


def export_usage():
    logs = [
        json.loads(line) for line in (WORK / "usage.jsonl").read_text().splitlines()
    ]
    data = {}
    for n in scores:
        d = read(n)
        data[n] = [
            r[1:5] for r in logs if r[0] == n and d["started"] <= r[-1] <= d["finished"]
        ]
    save("usage", data)


if __name__ == "__main__":
    if "--export" in sys.argv:
        export_usage()
    assert read("input") == {"days": days(), "questions": Q}
    rows = read("usage")
    lines = [
        "# 第十三阶段逐题复核",
        "",
        "每题依次给出参考要点、各组得分、回答原文和回答模型实际读到的全部候选。前十题满分各 2，最后两题各 1，单独统计。",
        "",
    ]
    for n, (label, s) in scores.items():
        d = read(n)
        qa = read(n + "_qa")
        assert [x["day"] for x in d["writes"]] == list(range(1, 31))
        assert [x["q"] for x in d["queries"]] == [x["q"] for x in qa] == Q
        assert all(len(x["context"]) <= 900 for x in d["queries"])
        print(
            label,
            sum(s[:10]),
            s.count(2),
            sum(s[10:]),
            sum(r[0] == "chat" for r in rows[n]),
            sum(r[1] for r in rows[n]),
            sum(r[2] for r in rows[n]),
            sum(a["usage"]["total_tokens"] for a in qa),
            round(sum(x["seconds"] for x in d["writes"]), 2),
            round(sum(x["seconds"] for x in d["queries"]) * 1000 / 12, 1),
        )
    for i, q in enumerate(Q):
        lines.extend([f"## Q{i + 1} {q}", "", keys[i], ""])
        for n, (label, s) in scores.items():
            ctx = read(n)["queries"][i]["context"] or "（无召回）"
            lines.extend(
                [
                    f"### {label} · {s[i]} 分",
                    "",
                    read(n + "_qa")[i]["answer"],
                    "",
                    "候选记忆",
                    "",
                    "```text",
                    ctx,
                    "```",
                    "",
                ]
            )
    (HERE / "answers.md").write_text("\n".join(lines), encoding="utf8")
